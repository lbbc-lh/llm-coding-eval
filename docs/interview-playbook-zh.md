# LLM Coding Eval 面试说明文档

## 1. 项目定位

这个项目是一个面向生产的 LLM 代码评测基础设施，用于系统化评估不同代码大模型在多类 coding benchmark 上的表现，而不是只跑一次脚本或只看模型输出文本。

核心目标是把以下链路打通：

- benchmark 数据集管理
- 模型生成接入
- 沙箱执行与测试
- 指标计算
- 实验结果存储
- leaderboard 与 dashboard 展示

它的重点不是“做一个模型 demo”，而是“构建一套可复现、可比较、可扩展的代码大模型评测平台”。

## 2. 项目目标

- 支持多种 benchmark，包括 HumanEval、MBPP、EvalPlus 和 SWE-bench-style repository task
- 支持多种模型接入方式，包括 OpenAI、OpenAI-compatible、vLLM 和 local mock
- 将模型生成结果放入隔离执行环境中真实运行
- 自动完成测试、错误分类、pass@k 等指标计算
- 将 task 级结果和 experiment 级结果持久化
- 提供 leaderboard 和 dashboard 方便对比模型表现

## 3. 系统架构

整体可以拆成七层：

1. Dataset Layer  
负责 benchmark 数据下载、转换、JSONL 统一 schema、过滤与采样。

2. Benchmark Plugin Layer  
针对不同 benchmark 生成不同 prompt 模板，定义 benchmark 元数据和 runtime image。

3. Generation Layer  
封装不同模型后端，统一生成请求与批量生成接口。

4. Harness Layer  
将模型输出注入测试流程。函数级任务走 `TestHarness`，仓库级任务走 `RepositoryHarness`。

5. Sandbox Layer  
在 Docker 隔离环境中执行生成代码，限制 CPU、内存、PID、网络与文件系统写入。

6. Metrics & Storage Layer  
汇总 pass@k、error rate、runtime 等指标，并写入 SQLite。

7. Visualization Layer  
通过 dashboard 和 leaderboard 展示实验结果与任务级细节。

## 4. 主流程图

```mermaid
flowchart TD
    A[选择 benchmark 和 dataset] --> B[加载 JSONL 任务]
    B --> C[按 difficulty tags task_id 过滤/采样]
    C --> D[Benchmark Plugin 构造 Prompt]
    D --> E[Model Adapter 批量生成代码]
    E --> F[缓存命中检查]
    F --> G[Harness 组装执行任务]
    G --> H{任务类型}
    H -->|function| I[TestHarness]
    H -->|repository| J[RepositoryHarness]
    I --> K[Docker Sandbox 执行]
    J --> L[构建 repo workspace / 应用 patch / 执行 test command]
    K --> M[得到执行结果]
    L --> M
    M --> N[错误分类 compile/runtime/timeout/wrong_answer]
    N --> O[写入 SQLite 实验记录]
    O --> P[计算 pass@k runtime error_rate]
    P --> Q[Leaderboard / Dashboard 展示]
```

## 5. Benchmark 设计

### 5.1 已支持 benchmark

- `HumanEval`
- `MBPP`
- `EvalPlus`
- `SWE-bench-style scaffold`

### 5.2 统一抽象方式

项目没有把每个 benchmark 写成一堆独立脚本，而是通过 benchmark plugin 做统一抽象。每个 plugin 至少包含：

- benchmark 名称
- prompt version
- 任务类型，函数级或仓库级
- 默认数据集路径
- 推荐 runtime image
- prompt 构造逻辑

这样的好处是：

- benchmark 可插拔
- prompt 模板可版本化
- 不同 benchmark 可以共用 runner、storage 和 dashboard

### 5.3 数据准备

数据准备支持两类模式：

- 从官方数据源下载后转换为统一 JSONL
- 从本地输入文件导入并转换

目前 HumanEval、MBPP、EvalPlus 已支持从官方源准备数据；SWE-bench 则支持将 official-style 导出记录映射为内部 repo task schema，但前提是你已经准备好本地 snapshot。

## 6. 模型接入层

Generation 层采用统一 adapter 接口，屏蔽不同模型后端差异。当前项目已支持：

- `openai`
- `local`
- `vllm`

这样做的价值在于：

- 更换模型时不需要改评测主流程
- 可以方便做 model matrix benchmark
- 后续扩展其他 provider 成本较低

## 7. Harness 与执行设计

### 7.1 函数级 benchmark

对于 HumanEval、MBPP、EvalPlus 这类任务，流程是：

- 将模型输出保存为 `solution.py`
- 生成对应测试 harness
- 在 Docker 沙箱中执行测试
- 根据 stderr/stdout 判断是 compile error、runtime error、timeout 还是 wrong answer

### 7.2 Repository-level benchmark

对于 SWE-bench-style 任务，当前项目已经做了最小 repo harness，支持：

- 从模型输出中解析 JSON patch 或 unified diff
- 构建临时 repository workspace
- 支持基于 `snapshot_path` 还原 repo 状态
- 支持 `test_patch`、`pre_test_commands` 和 `test_command`
- 在 workspace 中应用 patch 并执行测试命令

这一层说明项目已经具备 repo-level repair evaluation 的基本骨架，而不是只停留在函数级 benchmark。

## 8. SWE-bench 当前真实状态

这一部分面试时一定要说准确。

当前状态更适合描述为：

`已经完成 SWE-bench-style repository evaluation scaffold 和最小可运行样例验证，但还不是完整的官方 SWE-bench 全量评测系统。`

原因是：

- 已有 `swebench` benchmark plugin
- 已有 repository harness
- 已支持 JSON patch、unified diff、snapshot path 和 test command
- 已有对应测试覆盖最小 repo-level workflow

但同时也要明确：

- 还没有宣称官方 SWE-bench 全量 benchmark 全部跑通
- 还没有做成完整的大规模 repo-level benchmark 生产评测集群
- 文档里也明确把下一步规划写成“实现真正的 SWE-bench repo-level runner”

所以面试时正确说法应该是：

> HumanEval、MBPP、EvalPlus 这几个函数级 benchmark 已经接通并能完成完整评测闭环。  
> SWE-bench 这块我已经做了 repo-level scaffold，包括 patch 解析、workspace 构建、snapshot 恢复和 test command 执行。  
> 但它目前还是最小可运行版本，不会把它描述成已经完整跑通官方全量 SWE-bench。

## 9. 评测指标设计

项目当前重点指标包括：

- `pass@1`
- `pass@5`
- `average_runtime`
- `error_rate`
- `compile_error_rate`
- `runtime_error_rate`
- `timeout_rate`
- `test_success_rate`

### 9.1 为什么要 pass@k

代码生成常常会采样多个候选结果。单看一次生成是否通过不够全面，pass@k 更能反映模型在多次采样下“是否有能力生成正确答案”。

项目里使用的是 HumanEval 论文中的 unbiased `pass@k` 估计方式，而不是简单计数。

### 9.2 为什么要错误分类

错误分类比一个总分更有诊断价值：

- `compile_error` 说明模型输出格式或语法有问题
- `runtime_error` 说明代码运行逻辑有问题
- `timeout` 说明算法复杂度或死循环存在问题
- `wrong_answer` 说明代码能跑但没通过断言

这对 prompt 优化、后处理优化和模型比较都很重要。

## 10. 评测流程图

```mermaid
flowchart TD
    A[读取 benchmark tasks] --> B[为每个 task 生成 n 个 sample]
    B --> C[缓存命中则复用 否则调用模型]
    C --> D[执行样本评测]
    D --> E{执行结果}
    E -->|passed| F[记录 passed]
    E -->|compile error| G[记录 compile_error]
    E -->|runtime error| H[记录 runtime_error]
    E -->|timeout| I[记录 timeout]
    E -->|wrong answer| J[记录 wrong_answer]
    F --> K[保存 task-level execution record]
    G --> K
    H --> K
    I --> K
    J --> K
    K --> L[按 task 分组统计成功样本数]
    L --> M[计算 pass@1 / pass@5]
    M --> N[汇总 runtime / error_rate / success_rate]
    N --> O[写入 experiment metrics]
    O --> P[Leaderboard 与 Dashboard 展示]
```

## 11. Runner 设计亮点

Runner 的设计不是串行脚本，而是偏基础设施思路：

- 先加载和采样任务
- 由 benchmark plugin 构造 prompt
- 按 batch 发起模型生成
- 对生成结果做缓存，减少重复调用
- 通过线程池并发执行样本评测
- 每个 sample 的执行结果都写入存储
- 最后聚合 experiment 级指标

这套设计的优点是：

- 能做稳定复现
- 能支持增量实验
- 能支持多模型矩阵评测
- 为后续扩展分布式 worker 留出空间

## 12. 存储与展示

结果会落到 SQLite 中，保存两类信息：

- task 级 execution record
- experiment 级 metrics summary

在此基础上，dashboard 支持：

- Overview
- Leaderboard
- Report
- Experiments
- Experiment Detail

这意味着项目不是“跑完就结束”，而是支持实验可追踪和结果回看。

## 13. 这个项目解决了什么工程问题

### 13.1 模型输出不稳定

模型常输出 markdown fence、解释性文字或非纯代码内容。项目通过 generation postprocess 和 harness 约束，尽量抽取出可执行代码，降低无效失败率。

### 13.2 benchmark 不统一

不同 benchmark 的数据格式、prompt 形式和运行依赖不同。项目通过统一 schema 和 benchmark plugin 做了标准化。

### 13.3 执行环境不可复现

如果直接在宿主机执行生成代码，风险高且结果不稳定。Docker sandbox 让执行环境、依赖和资源限制更可控。

### 13.4 实验无法对比

如果没有结果存储和 dashboard，每次实验只能看临时日志，很难做跨模型、跨 benchmark 对比。项目用 SQLite 和 leaderboard 解决了这一点。

## 14. 面试时可以这样介绍项目

> 这是一个 LLM coding evaluation infrastructure，核心目标是把代码模型评测从零散脚本升级成可复现的平台能力。  
> 系统支持 HumanEval、MBPP、EvalPlus 这类函数级 benchmark，也有 SWE-bench-style 的 repo-level scaffold。  
> 主链路是 benchmark 数据准备、prompt 构造、模型生成、Docker 沙箱执行、错误分类、pass@k 统计、SQLite 存储以及 dashboard 展示。  
> 我比较看重的是把模型调用、执行环境、测试、指标和实验追踪打通，而不是只得到一个 pass@1 数字。

## 15. 高频追问回答

### 15.1 为什么不能只看模型输出文本

因为代码任务最终是执行正确性问题，不是文本相似性问题。必须真实运行代码并执行测试，才能判断结果是否可用。

### 15.2 为什么要用 Docker sandbox

因为模型生成代码本身是不可信输入。需要隔离执行环境，限制资源、网络和权限，避免污染宿主机，也避免不同实验环境不一致。

### 15.3 pass@k 和 success rate 有什么区别

`test_success_rate` 是 sample 级别通过率，反映所有生成样本中有多少真正通过。  
`pass@k` 是 task 级别指标，反映对一个任务来说，采样 k 次是否有机会命中正确答案。

### 15.4 为什么要做 benchmark plugin

因为不同 benchmark 的 prompt 形式、runtime image、task 类型不同。plugin 化之后，可以共用同一套 runner 和 storage，而不是每个 benchmark 一套脚本。

### 15.5 SWE-bench 到底做到哪一步

最安全说法：

> 我已经做了 repo-level scaffold，支持 patch 解析、workspace 构建、snapshot 恢复和 test command 执行，也有最小样例和测试覆盖。  
> 但目前不把它说成完整跑通了官方 SWE-bench 全量 benchmark。

## 16. 简历表述建议

如果要写简历，建议写成：

> 设计并实现 LLM 代码评测基础设施，支持 HumanEval、MBPP、EvalPlus 等 benchmark 的自动化评测，打通模型生成、Docker 沙箱执行、pass@k 指标计算、实验存储与 dashboard 展示；并实现 SWE-bench-style repo-level evaluation scaffold。

不要写成：

> 完整跑通 SWE-bench 并完成全量 benchmark 评测

除非你真的做到了。

## 17. 3 分钟速背版

> 这个项目是一个 LLM coding eval 平台，不是单次 demo。  
> 它把 benchmark 数据集、prompt 构造、模型生成、沙箱执行、测试打分、结果存储和 dashboard 展示整合成了一条完整链路。  
> 已经支持 HumanEval、MBPP、EvalPlus，函数级 benchmark 可以完成完整评测；SWE-bench 这块我已经做了 repo-level scaffold，但不会夸大成全量官方 benchmark 已经全部跑通。  
> 指标上除了 pass@1、pass@5，我也会看 compile error、runtime error、timeout 和 success rate，因为这些更有利于分析模型失败模式。  
> 这个项目的价值在于把代码模型评测做成基础设施能力，方便后续扩 benchmark、扩模型和做版本对比。

