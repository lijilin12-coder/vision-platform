#pragma once

// 让方案助手在后台运行（docs/ddd/19-assistant-web.md §4.1）。
//
// 助手的一次会话要跑很久（几十秒到几分钟）。命令行可以等它跑完；一直开着的服务不行——
// 一个 HTTP 请求不能挂几分钟，人也要看到进度、能喊停。
// 应用服务（AssistService）不管线程；这里开一个后台线程去调用它，和 StationRunner 是同一个办法。
//
// 这里的几条限制说的是“这个进程怎么安排线程”，不是检测方案的业务规则，所以写在这里而不是领域层：
//   - 同一时间只跑一个会话
//   - 会话还在跑的时候不能放弃它（先取消，等它停下来）

#include <atomic>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "platform.h"

namespace vision::platform {

// 可以选的一个顾问
struct AdvisorOption {
    std::string id;
    std::string name;       // 给人看的名字
    bool external = false;  // 会不会把数据发到本机之外
    std::string endpoint;   // 发到哪里（只有主机名）。不外发的为空
    bool available = true;
    std::string unavailableReason;
};

class AssistRunner {
public:
    using AdvisorFactory = std::function<Result<std::unique_ptr<assistant::RecipeAdvisor>>()>;

    explicit AssistRunner(Platform& platform);
    // 请正在跑的会话停下，等它结束。正在等大模型回答时，要等这一次调用结束
    ~AssistRunner();
    AssistRunner(const AssistRunner&) = delete;
    AssistRunner& operator=(const AssistRunner&) = delete;

    // 加一个大模型顾问。configFile 的格式和 `vision-cli assist run --llm` 用的一样；顾问的 ID 是文件名去掉 .json。
    // 密钥只从配置里写的那个环境变量读。要在开始处理请求之前调用。
    Status addLlmAdvisor(const std::string& configFile);
    // 加一个别的顾问（测试用）
    void addAdvisor(AdvisorOption option, AdvisorFactory factory);
    std::vector<AdvisorOption> advisors() const;

    // 开始一次会话，在后台运行。等到会话真的开始了（任务书检查通过、候选方案搭好）才返回：
    // 任务书有问题时，当场返回那个错误。已经有一个在跑：assistant.busy。
    Result<assistant::SessionView> start(const assistant::AssistRequest& request, const std::string& advisorId);
    // 请它停下。两轮之间生效；之后照常做盲测、出报告。这个会话没有在跑：assistant.not_running
    Status cancel(const std::string& sessionId);
    // 放弃。还在跑的时候拒绝（assistant.still_running）：会话在后台线程的内存里，
    // 这边从文件里读出一份来改了再存，会被后台线程下一轮的保存盖掉。
    Status abandon(const std::string& sessionId);

    bool isRunning(const std::string& sessionId) const;
    bool cancelRequested(const std::string& sessionId) const;
    // 这个会话在后台出错停下时的原因（本进程里记着的；重启之后就没有了）。没有则为空
    std::string failureOf(const std::string& sessionId) const;
    // 等后台的会话结束（测试用）
    void wait();

private:
    struct Job;
    struct Advisor {
        AdvisorOption option;
        AdvisorFactory factory;
        std::function<bool(std::string&)> available;  // 现在能不能用；不能时写明原因
    };

    Platform& platform_;
    http::CurlCommandHttpClient http_;  // 大模型顾问发请求用
    std::mutex startMutex_;             // start() 一次只进一个
    mutable std::mutex mutex_;          // 保护下面这些
    std::vector<Advisor> advisors_;
    std::shared_ptr<Job> job_;          // 正在跑的，或者刚跑完还没收拾的
    std::map<std::string, std::string> failures_;
};

// 哪些方案是“还没被采纳的候选方案”：方案 ID → 助手会话 ID。
// 要同时问方案编排和方案助手两个上下文，所以这段拼接在组装这一层，两个上下文互相不认识。
std::map<std::string, std::string> unadoptedCandidates(Platform& platform);

}  // namespace vision::platform
