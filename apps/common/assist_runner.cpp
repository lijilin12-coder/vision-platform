#include "assist_runner.h"

#include <cstdlib>
#include <fstream>
#include <future>
#include <sstream>

#include <nlohmann/json.hpp>

#include "vision/assist_adapters/search_advisor.h"
#include "vision/common/log.h"
#include "vision/llm/llm_advisor.h"

namespace vision::platform {

namespace {

using nlohmann::json;

// "https://api.example.com/v1" → "api.example.com"。给人看“数据会发到哪里”，所以只留主机名
std::string hostOf(const std::string& url) {
    auto begin = url.find("://");
    begin = begin == std::string::npos ? 0 : begin + 3;
    const auto end = url.find_first_of("/:?", begin);
    return url.substr(begin, end == std::string::npos ? std::string::npos : end - begin);
}

// 和大模型的全部往来另存一个文件：事后可以核对到底发出去了什么（没有密钥：密钥在请求头里，不在这里）
void saveTranscript(const llm::LlmAdvisor& advisor, std::filesystem::path file) {
    json calls = json::array();
    for (const auto& c : advisor.calls()) {
        calls.push_back({{"request", json::parse(c.requestBody, nullptr, false)}, {"reply", c.replyText},
                         {"httpStatus", c.httpStatus}, {"attempts", c.attempts}, {"seconds", c.seconds},
                         {"inputTokens", c.inputTokens}, {"outputTokens", c.outputTokens}, {"error", c.error}});
    }
    file.replace_extension(".llm.json");
    std::ofstream(file, std::ios::binary) << calls.dump(2, ' ', false, json::error_handler_t::replace) << "\n";
}

}  // namespace

struct AssistRunner::Job {
    std::thread thread;
    std::atomic<bool> cancel{false}, done{false};
    std::string sessionId;  // 由 AssistRunner::mutex_ 保护
};

AssistRunner::AssistRunner(Platform& platform) : platform_(platform) {
    addAdvisor({"search", "参数搜索（不用大模型，什么都不外发）", false, "", true, ""},
               []() -> Result<std::unique_ptr<assistant::RecipeAdvisor>> {
                   return std::unique_ptr<assistant::RecipeAdvisor>(std::make_unique<assist_adapters::SearchAdvisor>());
               });
}

AssistRunner::~AssistRunner() {
    std::shared_ptr<Job> job;
    {
        std::lock_guard<std::mutex> lock(mutex_);
        job = job_;
    }
    if (!job) return;
    job->cancel = true;
    if (job->thread.joinable()) job->thread.join();
}

void AssistRunner::addAdvisor(AdvisorOption option, AdvisorFactory factory) {
    std::lock_guard<std::mutex> lock(mutex_);
    advisors_.push_back({std::move(option), std::move(factory), {}});
}

Status AssistRunner::addLlmAdvisor(const std::string& configFile) {
    const std::filesystem::path path = pathFromUtf8(configFile);
    std::ifstream in(path, std::ios::binary);
    if (!in) return Status::failure("assistant.llm_config", "无法读取大模型配置 " + configFile);
    std::stringstream text;
    text << in.rdbuf();
    auto parsed = llm::parseLlmConfig(text.str());
    if (!parsed) return parsed.error();
    const llm::LlmConfig config = parsed.value();

    AdvisorOption option;
    option.id = pathToUtf8(path.stem());
    option.name = "大模型 " + config.model;
    option.external = true;
    option.endpoint = hostOf(config.baseUrl);
    {
        std::lock_guard<std::mutex> lock(mutex_);
        for (const auto& a : advisors_) {
            if (a.option.id == option.id) return Status::failure("assistant.llm_config", "有两个大模型配置都叫 " + option.id);
        }
    }
    // 密钥每次用的时候才从环境变量读：不存在这个对象里，也就不会出现在任何回复和日志里
    const auto keyOf = [env = config.apiKeyEnv]() -> std::string {
        const char* key = std::getenv(env.c_str());
        return key == nullptr ? "" : key;
    };
    Advisor advisor;
    advisor.option = std::move(option);
    advisor.available = [keyOf, env = config.apiKeyEnv](std::string& reason) {
        if (!keyOf().empty()) return true;
        reason = "环境变量 " + env + " 没有设置（启动服务之前设置它）";
        return false;
    };
    advisor.factory = [this, config, keyOf]() -> Result<std::unique_ptr<assistant::RecipeAdvisor>> {
        auto protocol = llm::makeProtocol(config, keyOf());
        if (!protocol) return protocol.error();
        return std::unique_ptr<assistant::RecipeAdvisor>(
            std::make_unique<llm::LlmAdvisor>(config, std::move(protocol).value(), http_, llm::fileImageLoader()));
    };
    std::lock_guard<std::mutex> lock(mutex_);
    advisors_.push_back(std::move(advisor));
    return Status::success();
}

std::vector<AdvisorOption> AssistRunner::advisors() const {
    std::lock_guard<std::mutex> lock(mutex_);
    std::vector<AdvisorOption> options;
    for (const auto& a : advisors_) {
        AdvisorOption o = a.option;
        if (a.available) o.available = a.available(o.unavailableReason);
        options.push_back(std::move(o));
    }
    return options;
}

Result<assistant::SessionView> AssistRunner::start(const assistant::AssistRequest& request, const std::string& advisorId) {
    using R = Result<assistant::SessionView>;
    std::lock_guard<std::mutex> starting(startMutex_);

    AdvisorFactory factory;
    std::shared_ptr<Job> finished;
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (job_ && !job_->done) return R::failure("assistant.busy", "已经有一个助手会话在运行。等它结束，或者先取消它");
        finished = std::move(job_);
        job_.reset();
        for (const auto& a : advisors_) {
            if (a.option.id != advisorId) continue;
            std::string reason;
            if (a.available && !a.available(reason)) return R::failure("assistant.advisor_unavailable", "顾问 " + advisorId + " 现在不能用：" + reason);
            factory = a.factory;
        }
    }
    if (finished && finished->thread.joinable()) finished->thread.join();  // 上一个已经跑完了，收拾它的线程
    if (!factory) return R::failure("assistant.advisor_not_found", "找不到顾问 " + advisorId);
    auto made = factory();
    if (!made) return made.error();
    std::shared_ptr<assistant::RecipeAdvisor> advisor = std::move(made).value();

    auto job = std::make_shared<Job>();
    // 后台线程通过它告诉这边：会话开始了（带着 ID），或者没能开始（带着原因）
    auto started = std::make_shared<std::promise<Result<std::string>>>();
    auto startedFuture = started->get_future();
    {
        std::lock_guard<std::mutex> lock(mutex_);
        job_ = job;
    }
    job->thread = std::thread([this, job, advisor, started, request] {
        struct Monitor final : assistant::RunMonitor {
            AssistRunner& runner;
            Job& job;
            std::promise<Result<std::string>>& started;
            bool told = false;
            Monitor(AssistRunner& r, Job& j, std::promise<Result<std::string>>& s) : runner(r), job(j), started(s) {}
            void sessionStarted(const std::string& sessionId) override {
                {
                    std::lock_guard<std::mutex> lock(runner.mutex_);
                    job.sessionId = sessionId;
                }
                told = true;
                started.set_value(sessionId);
            }
            bool cancelRequested() override { return job.cancel; }
        } monitor(*this, *job, *started);

        const auto result = platform_.assist.run(request, *advisor, &monitor);
        if (!monitor.told) {
            // 会话没能开始：任务书有问题。start() 正等着这个结果
            started->set_value(result ? Result<std::string>::failure("assistant.not_started", "会话没有开始")
                                      : Result<std::string>(result.error()));
        } else {
            std::string sessionId;
            {
                std::lock_guard<std::mutex> lock(mutex_);
                sessionId = job->sessionId;
                if (!result) failures_[sessionId] = result.error().message;
            }
            if (!result) log::error("assist", "助手会话出错停下", {{"session", sessionId}, {"message", result.error().message}});
            if (const auto* llmAdvisor = dynamic_cast<const llm::LlmAdvisor*>(advisor.get())) {
                saveTranscript(*llmAdvisor, platform_.assistSessions.fileOf(sessionId));
            }
        }
        job->done = true;
    });

    auto sessionId = startedFuture.get();
    if (!sessionId) {
        job->thread.join();
        std::lock_guard<std::mutex> lock(mutex_);
        job_.reset();
        return sessionId.error();
    }
    return platform_.assist.getSession(sessionId.value());
}

Status AssistRunner::cancel(const std::string& sessionId) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!job_ || job_->done || job_->sessionId != sessionId) {
        return Status::failure("assistant.not_running", "这个助手会话没有在运行");
    }
    job_->cancel = true;
    return Status::success();
}

Status AssistRunner::abandon(const std::string& sessionId) {
    if (isRunning(sessionId)) {
        return Status::failure("assistant.still_running", "这个助手会话还在运行。先取消，等它停下来再放弃");
    }
    return platform_.assist.abandon(sessionId);
}

bool AssistRunner::isRunning(const std::string& sessionId) const {
    std::lock_guard<std::mutex> lock(mutex_);
    return job_ && !job_->done && job_->sessionId == sessionId;
}

bool AssistRunner::cancelRequested(const std::string& sessionId) const {
    std::lock_guard<std::mutex> lock(mutex_);
    return job_ && job_->sessionId == sessionId && job_->cancel;
}

std::string AssistRunner::failureOf(const std::string& sessionId) const {
    std::lock_guard<std::mutex> lock(mutex_);
    const auto it = failures_.find(sessionId);
    return it == failures_.end() ? "" : it->second;
}

void AssistRunner::wait() {
    std::lock_guard<std::mutex> starting(startMutex_);
    std::shared_ptr<Job> job;
    {
        std::lock_guard<std::mutex> lock(mutex_);
        job = job_;
    }
    if (job && job->thread.joinable()) job->thread.join();
}

std::map<std::string, std::string> unadoptedCandidates(Platform& platform) {
    std::map<std::string, std::string> candidates;
    for (const auto& sessionId : platform.assist.listSessions()) {
        const auto view = platform.assist.getSession(sessionId);
        if (view && view.value().status != "adopted") candidates[view.value().candidateRecipeId] = sessionId;
    }
    return candidates;
}

}  // namespace vision::platform
