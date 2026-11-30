#include <algorithm>
#include <chrono>
#include <map>

#include "report_markdown.h"
#include "vision/assistant/api.h"
#include "vision/assistant/domain/ports.h"
#include "vision/common/id.h"

namespace vision::assistant {

namespace {

using Clock = std::chrono::steady_clock;

double secondsSince(Clock::time_point t) { return std::chrono::duration<double>(Clock::now() - t).count(); }

// 现在是什么时候（1970 年以来的毫秒）。只用来给会话记一个开始时间，不参与任何规则
std::int64_t wallClockMs() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
}

Result<DataSharing> parseSharing(const std::string& s) {
    if (s.empty() || s == "no-images") return DataSharing::NoImages;
    if (s == "thumbnails") return DataSharing::Thumbnails;
    if (s == "originals") return DataSharing::Originals;
    return Result<DataSharing>::failure("assistant.bad_data_sharing", "数据外发策略只能是 no-images、thumbnails 或 originals");
}

EvaluationData toData(const Evaluation& e) {
    EvaluationData d;
    d.truthOk = e.truthOk;
    d.truthNg = e.truthNg;
    d.misses = e.misses;
    d.falseAlarms = e.falseAlarms;
    d.errors = e.errors;
    d.meanMs = e.meanMs;
    d.maxMs = e.maxMs;
    d.meetsCriteria = e.meetsCriteria;
    d.wrongCaseIds = e.wrongCaseIds;
    return d;
}

RobustnessView toView(const RobustnessResult& r) {
    return {r.kind, r.level, r.total, r.misses, r.falseAlarms, r.errors, r.meetsCriteria};
}

std::vector<RobustnessView> toViews(const std::vector<RobustnessResult>& results) {
    std::vector<RobustnessView> views;
    for (const auto& r : results) views.push_back(toView(r));
    return views;
}

const char* outcomeName(RoundOutcome o) {
    switch (o) {
        case RoundOutcome::Pending: return "pending";
        case RoundOutcome::Applied: return "applied";
        case RoundOutcome::AdvisorFinished: return "finished";
        case RoundOutcome::Abandoned: return "abandoned";
        case RoundOutcome::RejectedByRules:
        case RoundOutcome::RejectedByEditor: return "rejected";
    }
    return "?";
}

TunableView toView(const Tunable& t, double best) { return {t.name(), t.min, t.max, t.initial, best, t.hint}; }

SessionView toView(const AssistSession& session) {
    const SessionState& s = session.state();
    const Workflow& wf = session.workflow();
    SessionView v;
    v.goal = s.brief.goal;
    v.goldenSetId = s.brief.goldenSetId;
    v.workflowId = wf.id();
    v.workflowName = wf.name();
    v.dataSharing = toString(s.brief.dataSharing);
    v.maxRounds = s.budget.maxRounds;
    v.maxSeconds = s.budget.maxSeconds;
    v.maxHardeningRounds = s.budget.hardeningRounds;
    v.startedAtMs = s.startedAtMs;
    v.phase = s.status == SessionStatus::InProgress ? (session.hardening() ? "hardening" : "tuning")
              : s.report                            ? "done"
                                                    : "finishing";
    for (const auto& t : wf.tunables()) {
        const auto best = s.bestValues.find(t.name());
        v.tunables.push_back(toView(t, best == s.bestValues.end() ? t.initial : best->second));
    }
    v.sessionId = s.id;
    v.candidateRecipeId = s.candidateRecipeId;
    v.status = toString(s.status);
    v.endReason = toString(s.endReason);
    v.advisor = s.advisor;
    v.rounds = static_cast<int>(s.rounds.size());
    // 每一轮开始时候选方案都停在“目前最好”的状态（没变好的会回退），所以只有保留下来的修改会改变“改之前的值”
    std::map<std::string, double> values = s.initialValues;
    for (const auto& r : s.rounds) {
        v.roundSeconds.push_back(r.seconds);
        if (r.decision == RoundDecision::Kept) ++v.kept;
        if (r.decision == RoundDecision::RolledBack) ++v.rolledBack;
        if (r.outcome == RoundOutcome::RejectedByRules || r.outcome == RoundOutcome::RejectedByEditor) ++v.rejected;

        RoundView rv;
        rv.index = r.index;
        rv.hardening = r.hardening;
        rv.seconds = r.seconds;
        for (const auto& c : r.proposal.changes) {
            const std::string name = c.nodeKey + "." + c.param;
            const auto before = values.find(name);
            rv.changes.push_back({name, before == values.end() ? 0.0 : before->second, c.value});
        }
        rv.rationale = r.proposal.rationale;
        rv.outcome = outcomeName(r.outcome);
        rv.rejectReason = r.rejectReason;
        rv.decision = r.decision == RoundDecision::Kept ? "kept" : r.decision == RoundDecision::RolledBack ? "rolled-back" : "none";
        if (r.evaluation) rv.evaluation = toData(*r.evaluation);
        if (!r.robustness.empty()) {
            rv.robustnessFailed = 0;
            for (const auto& p : r.robustness) rv.robustnessFailed += p.meetsCriteria ? 0 : 1;
        }
        if (r.decision == RoundDecision::Kept) {
            for (const auto& c : rv.changes) values[c.name] = c.to;
        }
        v.roundList.push_back(std::move(rv));
    }
    v.hardeningRounds = s.hardeningRounds;
    if (s.baseline) v.baseline = toData(*s.baseline);
    if (s.best) {
        v.tuning = toData(*s.best);
        v.tuningMeetsCriteria = s.best->meetsCriteria;
    }
    if (s.blind) {
        v.blind = toData(*s.blind);
        v.blindMeetsCriteria = s.blind->meetsCriteria;
    }
    v.robustness = toViews(s.bestRobustness ? *s.bestRobustness : s.robustness);
    v.robustnessWhenFirstMet = toViews(s.robustnessWhenFirstMet);
    v.valuesWhenFirstMet = s.valuesWhenFirstMet;
    v.finalValues = s.bestValues;
    if (s.report) {
        v.overfitSuspected = s.report->overfitSuspected;
        v.notes = s.report->notes;
    }
    v.reportMarkdown = renderReport(s, wf);
    return v;
}

// 一次会话进行中用到的东西
struct Lab {
    CandidateEditor& editor;
    TrialRunner& runner;
    GoldenCases& golden;
    std::string goldenSetId;
    std::string recipeId;
    std::map<std::string, CaseInfo> cases;          // 用例 ID → 用例
    std::map<std::string, std::string> nodeIdOf;    // 工作流里节点的名字 → 候选方案里的节点 ID
    std::map<std::string, std::string> keyOfNode;   // 反过来

    Status apply(const std::vector<TunableEdit>& edits) {
        for (const auto& e : edits) {
            if (auto st = editor.setParam(recipeId, nodeIdOf.at(e.nodeKey), e.param, ParamValue(e.value)); !st) return st;
        }
        return Status::success();
    }

    // 在一组用例上实际运行候选方案，再交给上线管理的评估规则。
    Result<Evaluation> evaluate(const std::vector<std::string>& caseIds, const std::optional<Perturbation>& perturbation,
                                std::vector<CaseObservation>* observations) {
        std::vector<CaseOutcome> outcomes;
        for (const auto& id : caseIds) {
            const CaseInfo& c = cases.at(id);
            CaseObservation o;
            o.caseId = id;
            o.truthNg = c.truthNg;
            o.imageRef = c.imageRef;
            double ms = 0;
            if (auto trial = runner.run(recipeId, c.imageRef, perturbation)) {
                o.verdict = trial.value().verdict;
                o.reasons = trial.value().reasons;
                ms = trial.value().durationMs;
                for (const auto& [name, text] : trial.value().outputs) {
                    // “节点ID.端口” → “工作流里节点的名字.端口”：顾问只认识工作流里的名字
                    const auto dot = name.find('.');
                    const auto key = keyOfNode.find(name.substr(0, dot));
                    if (dot != std::string::npos && key != keyOfNode.end()) o.outputs[key->second + name.substr(dot)] = text;
                }
            } else {
                o.verdict = "ERROR";  // 跑不起来也是一种结果，如实计入评估
                o.reasons.push_back(trial.error().message);
            }
            outcomes.push_back({id, o.verdict, ms});
            if (observations != nullptr) observations->push_back(std::move(o));
        }
        auto data = golden.evaluate(goldenSetId, outcomes);
        if (!data) return data.error();
        Evaluation e;
        e.caseIds = caseIds;
        e.truthOk = data.value().truthOk;
        e.truthNg = data.value().truthNg;
        e.misses = data.value().misses;
        e.falseAlarms = data.value().falseAlarms;
        e.errors = data.value().errors;
        e.meanMs = data.value().meanMs;
        e.maxMs = data.value().maxMs;
        e.meetsCriteria = data.value().meetsCriteria;
        e.wrongCaseIds = data.value().wrongCaseIds;
        return e;
    }
};

// 稳健性检查：对调参集的图像逐一做工作流声明的扰动，重新评估
// wrongCases：顺便收集判错的用例在扰动之后的表现（每种扰动最多 2 个），供顾问在加固阶段参考。
Result<std::vector<RobustnessResult>> probeRobustness(const Workflow& wf, Lab& lab, const std::vector<std::string>& tuning,
                                                      std::vector<ProbeObservation>* wrongCases = nullptr) {
    constexpr int kWrongCasesPerProbe = 2;
    std::vector<RobustnessResult> results;
    for (const auto& probe : wf.probes()) {
        for (const double level : probe.levels) {
            std::vector<CaseObservation> observations;
            auto e = lab.evaluate(tuning, Perturbation{toString(probe.kind), level}, &observations);
            if (!e) return e.error();
            if (wrongCases != nullptr) {
                int taken = 0;
                for (auto& o : observations) {
                    if (taken >= kWrongCasesPerProbe) break;
                    if (o.verdict == (o.truthNg ? "NG" : "OK")) continue;
                    wrongCases->push_back({toString(probe.kind), level, std::move(o)});
                    ++taken;
                }
            }
            results.push_back({toString(probe.kind), level, e.value().total(), e.value().misses, e.value().falseAlarms,
                               e.value().errors, e.value().meetsCriteria});
        }
    }
    return results;
}

// 按工作流搭出候选方案
Status buildCandidate(const Workflow& wf, Lab& lab) {
    auto recipe = lab.editor.createRecipe("助手候选 - " + wf.name());
    if (!recipe) return recipe.error();
    lab.recipeId = recipe.value();
    for (const auto& n : wf.nodes()) {
        auto id = lab.editor.addNode(lab.recipeId, n.operatorId);
        if (!id) return id.error();
        lab.nodeIdOf[n.key] = id.value();
        lab.keyOfNode[id.value()] = n.key;
        for (const auto& [param, value] : n.params) {
            if (auto st = lab.editor.setParam(lab.recipeId, id.value(), param, value); !st) return st;
        }
    }
    const auto endpoint = [&lab](const std::string& s) {
        const auto dot = s.find('.');
        return lab.nodeIdOf.at(s.substr(0, dot)) + s.substr(dot);
    };
    for (const auto& e : wf.edges()) {
        if (auto st = lab.editor.connect(lab.recipeId, endpoint(e.from), endpoint(e.to)); !st) return st;
    }
    for (const auto& t : wf.tunables()) {
        if (auto st = lab.editor.setParam(lab.recipeId, lab.nodeIdOf.at(t.nodeKey), t.param, ParamValue(t.initial)); !st) return st;
    }
    return Status::success();
}

// 给候选方案配上任务书提供的匹配模板（docs/ddd/07-recipe-assistant.md §8.5）。
// 模板不是从相机的原图上框的，而是从工作流指定的那个端口的输出上框：
// 定位节点看到的是经过了前面预处理的图像，模板必须和它是同一种图像。
Status installTemplates(const Workflow& wf, const InspectionBrief& brief, Lab& lab) {
    for (const auto& slot : wf.templateSlots()) {
        const auto choice = std::find_if(brief.templates.begin(), brief.templates.end(),
                                         [&](const TemplateChoice& t) { return t.slot == slot.name; });
        if (choice == brief.templates.end()) continue;  // 不会发生：聚合在开始会话时已经检查过（A12）
        const auto dot = slot.source.find('.');
        auto source = lab.runner.outputImage(lab.recipeId, lab.cases.at(choice->caseId).imageRef,
                                             lab.nodeIdOf.at(slot.source.substr(0, dot)), slot.source.substr(dot + 1));
        if (!source) {
            return Status::failure(source.error().code, "取不到用来框模板“" + slot.name + "”的图像（" + slot.source + "）：" + source.error().message);
        }
        auto id = lab.editor.createTemplate(lab.recipeId, slot.name, source.value(), choice->x, choice->y, choice->width, choice->height);
        if (!id) return Status::failure(id.error().code, "模板“" + slot.name + "”创建失败：" + id.error().message);
        if (auto st = lab.editor.setParam(lab.recipeId, lab.nodeIdOf.at(slot.nodeKey), slot.param, ParamValue(id.value())); !st) return st;
    }
    return Status::success();
}

}  // namespace

AssistService::AssistService(WorkflowRepository& workflows, AssistSessionRepository& sessions, CandidateEditor& editor,
                             TrialRunner& runner, GoldenCases& golden, EventPublisher& events)
    : workflows_(workflows), sessions_(sessions), editor_(editor), runner_(runner), golden_(golden), events_(events) {}

Result<SessionView> AssistService::run(const AssistRequest& request, RecipeAdvisor& advisor, RunMonitor* monitor) {
    using R = Result<SessionView>;
    const auto started = Clock::now();

    auto workflow = workflows_.find(request.workflowId);
    if (!workflow) return R::failure("assistant.workflow_not_found", "找不到工作流 " + request.workflowId);
    auto sharing = parseSharing(request.dataSharing);
    if (!sharing) return sharing.error();
    auto cases = golden_.cases(request.goldenSetId);
    if (!cases) return cases.error();

    Lab lab{editor_, runner_, golden_, request.goldenSetId, {}, {}, {}, {}};
    std::vector<std::string> allCaseIds;
    std::vector<std::pair<std::string, bool>> withTruth;
    for (const auto& c : cases.value()) {
        lab.cases[c.id] = c;
        allCaseIds.push_back(c.id);
        withTruth.emplace_back(c.id, c.truthNg);
    }

    InspectionBrief brief;
    brief.goal = request.goal;
    brief.goldenSetId = request.goldenSetId;
    brief.dataSharing = sharing.value();
    brief.blindCaseIds =
        request.blindCaseIds.empty() ? chooseBlindCases(withTruth, request.blindFraction, request.seed) : request.blindCaseIds;
    for (const auto& t : request.templates) brief.templates.push_back({t.slot, t.caseId, t.x, t.y, t.width, t.height});

    if (auto st = buildCandidate(*workflow, lab); !st) return st.error();

    auto created = AssistSession::start(newUuid(), brief,
                                        Budget{request.maxRounds, request.maxSeconds, request.hardeningRounds}, *workflow,
                                        advisor.name(), allCaseIds, lab.recipeId, wallClockMs());
    if (!created) return created.error();
    AssistSession session = std::move(created).value();
    // 会话开始时聚合已经确认：每个模板槽都有模板，并且都取自调参集（A12）。现在才真的去框
    if (auto st = installTemplates(*workflow, session.state().brief, lab); !st) return st.error();
    const auto save = [&]() -> Status {
        if (auto st = sessions_.save(session); !st) return st;
        events_.publishAll(session.pullEvents());
        return Status::success();
    };
    const std::vector<std::string> tuning = session.state().tuningCaseIds;
    // 先存一次，再把会话 ID 交出去：从这一刻起，别的线程可以用 getSession 看进度
    if (auto st = save(); !st) return st.error();
    if (monitor != nullptr) monitor->sessionStarted(session.state().id);

    // 从这里开始的步骤如果做不下去（图像读不出来、仓储写不进去……），不能把会话留在“进行中”：
    // 没有人会再来推进它。所以包成一个函数，失败了就把会话记为“出错结束”。
    const auto work = [&]() -> Status {
    // ---- 初始评估 ----
    std::vector<CaseObservation> bestObservations;
    auto baseline = lab.evaluate(tuning, std::nullopt, &bestObservations);
    if (!baseline) return baseline.error();
    std::vector<ProbeObservation> bestProbeObservations;
    std::optional<std::vector<RobustnessResult>> baselineRobustness;
    if (session.needsRobustness(baseline.value())) {
        auto probed = probeRobustness(*workflow, lab, tuning, &bestProbeObservations);
        if (!probed) return probed.error();
        baselineRobustness = std::move(probed).value();
    }
    if (auto st = session.recordBaseline(baseline.value(), std::move(baselineRobustness)); !st) return st.error();
    if (auto st = save(); !st) return st.error();

    // ---- 迭代：循环由这里驱动，顾问每一轮只被问一次（D7-2）----
    while (session.status() == SessionStatus::InProgress) {
        const auto roundStarted = Clock::now();
        // 取消只在两轮之间生效：一轮做到一半不打断
        if (monitor != nullptr && monitor->cancelRequested()) {
            (void)session.end(EndReason::Cancelled);
            break;
        }
        if (!session.beginRound(secondsSince(started))) break;  // 预算用尽，会话已经结束（A6）

        auto proposal = advisor.propose(session.advisorView(bestObservations, bestProbeObservations));
        if (!proposal) {
            (void)session.end(EndReason::Failed);  // 顾问出错（例如网络不通）：交出目前最好的候选方案
            break;
        }
        auto edits = session.submitProposal(std::move(proposal).value());
        if (!edits) {  // 被规则拒绝（A10），已经记录在案；下一轮顾问会在历史里看到原因
            if (auto st = save(); !st) return st.error();
            continue;
        }
        if (session.status() != SessionStatus::InProgress) break;  // 顾问建议结束

        if (auto applied = lab.apply(edits.value()); !applied) {
            // 方案编排拒绝了（A2）：如实记录，并把候选方案恢复原状
            const auto restore = session.editorRejected(applied.error().message, secondsSince(roundStarted));
            if (auto st = lab.apply(restore); !st) return st.error();
            if (auto st = save(); !st) return st.error();
            continue;
        }

        std::vector<CaseObservation> observations;
        auto evaluation = lab.evaluate(tuning, std::nullopt, &observations);
        if (!evaluation) return evaluation.error();
        // 和目前最好的比：怎么算“更好”由上线管理的评估规则说了算
        const EvaluationData now = toData(evaluation.value()), best = toData(*session.state().best);
        const Comparison tuningComparison = golden_.betterThan(now, best)   ? Comparison::Better
                                            : golden_.betterThan(best, now) ? Comparison::Worse
                                                                            : Comparison::Equal;
        // 调参集达标了才值得做稳健性检查（它要把调参集再跑好几遍）
        std::optional<std::vector<RobustnessResult>> robustness;
        std::vector<ProbeObservation> probeObservations;
        if (session.needsRobustness(evaluation.value())) {
            auto probed = probeRobustness(*workflow, lab, tuning, &probeObservations);
            if (!probed) return probed.error();
            robustness = std::move(probed).value();
        }
        const std::size_t roundIndex = session.state().rounds.size() - 1;
        auto rollback = session.recordEvaluation(std::move(evaluation).value(), tuningComparison, std::move(robustness),
                                                 secondsSince(roundStarted));
        if (!rollback) return rollback.error();
        if (session.state().rounds[roundIndex].decision == RoundDecision::Kept) {
            bestObservations = std::move(observations);
            bestProbeObservations = std::move(probeObservations);
        } else if (auto st = lab.apply(rollback.value()); !st) {
            return st.error();
        }
        if (auto st = save(); !st) return st.error();
    }

    // 循环结束了，存一次：看进度的人这时看到的是“正在做盲测和报告”
    if (auto st = save(); !st) return st.error();

    // ---- 结束之后：盲测（只一次，A7）、稳健性检查、报告 ----
    if (!session.state().brief.blindCaseIds.empty()) {
        auto blind = lab.evaluate(session.state().brief.blindCaseIds, std::nullopt, nullptr);
        if (!blind) return blind.error();
        if (auto st = session.recordBlindEvaluation(std::move(blind).value()); !st) return st.error();
    }
    // 达标的候选方案在迭代过程中已经做过稳健性检查；没有达标的在这里补做一次，报告里照样要有
    if (!workflow->probes().empty() && !session.state().bestRobustness) {
        auto probed = probeRobustness(*workflow, lab, tuning);
        if (!probed) return probed.error();
        if (auto st = session.recordRobustness(std::move(probed).value()); !st) return st.error();
    }
    if (auto st = session.generateReport(secondsSince(started)); !st) return st.error();
    return save();
    };  // work

    if (auto st = work(); !st) {
        if (session.status() == SessionStatus::InProgress) (void)session.end(EndReason::Failed);
        (void)save();
        return st.error();
    }
    return toView(session);
}

Status AssistService::adopt(const std::string& sessionId) {
    auto session = sessions_.find(sessionId);
    if (!session) return Status::failure("assistant.session_not_found", "找不到助手会话 " + sessionId);
    if (auto st = session->adopt(); !st) return st;
    if (auto st = sessions_.save(*session); !st) return st;
    events_.publishAll(session->pullEvents());
    return Status::success();
}

Status AssistService::abandon(const std::string& sessionId) {
    auto session = sessions_.find(sessionId);
    if (!session) return Status::failure("assistant.session_not_found", "找不到助手会话 " + sessionId);
    if (auto st = session->abandon(); !st) return st;
    if (auto st = sessions_.save(*session); !st) return st;
    events_.publishAll(session->pullEvents());
    return Status::success();
}

Result<SessionView> AssistService::getSession(const std::string& sessionId) const {
    auto session = sessions_.find(sessionId);
    if (!session) return Result<SessionView>::failure("assistant.session_not_found", "找不到助手会话 " + sessionId);
    return toView(*session);
}

std::vector<std::string> AssistService::listSessions() const { return sessions_.list(); }

std::vector<WorkflowView> AssistService::listWorkflows() const {
    std::vector<WorkflowView> views;
    for (const auto& id : workflows_.list()) {
        const auto wf = workflows_.find(id);
        if (!wf) continue;  // 文件坏了的不列出来
        WorkflowView v;
        v.id = wf->id();
        v.version = wf->version();
        v.name = wf->name();
        v.description = wf->description();
        for (const auto& n : wf->nodes()) v.nodes.push_back({n.key, n.operatorId});
        for (const auto& t : wf->tunables()) v.tunables.push_back(toView(t, t.initial));
        for (const auto& slot : wf->templateSlots()) v.templateSlots.push_back({slot.name, slot.source, slot.hint});
        views.push_back(std::move(v));
    }
    return views;
}

}  // namespace vision::assistant
