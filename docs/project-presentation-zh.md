# LLM 代码评测基础设施

## 1. 项目标题

LLM Coding Evaluation Infrastructure  
面向生产的代码大模型评测平台

讲解要点：

- 这是一个用于评测代码生成模型能力的基础设施项目。
- 核心不是做单次 demo，而是做可复现、可扩展、可比较的 benchmark 平台。

## 2. 项目背景

为什么要做这个项目：

- 代码大模型容易演示，但难以严谨评估。
- 只看模型输出文本没有意义，必须真正运行代码并执行测试。
- 不同 benchmark、不同模型、不同运行环境之间需要统一管理。
- 实际工程里，评测流程常常分散在脚本、notebook 和手工操作中，不利于复现。

## 3. 项目目标

我希望这个系统具备以下能力：

- 支持多个代码 benchmark
- 支持多个模型接入方式
- 支持安全执行生成代码
- 自动完成测试、打分、结果存储
- 提供可展示的 dashboard 和实验报告

## 4. 系统架构

整体链路：

`benchmark dataset -> provider adapter -> generation -> Docker sandbox -> test harness -> metrics -> database -> dashboard`

设计原则：

- benchmark 可插拔
- provider 可插拔
- 执行环境可隔离
- 结果可复现、可追踪

## 5. Benchmark 层设计

已支持的 benchmark 框架：

- HumanEval
- MBPP
- EvalPlus
- SWE-bench scaffold

实现内容：

- 从官方源下载 benchmark 数据集
- 转换成统一 JSONL schema
- 为不同 benchmark 提供不同 prompt 模板
- 支持过滤、采样和真实数据集准备脚本

## 6. 模型接入层设计

当前支持：

- OpenAI
- OpenAI-compatible 接口
- vLLM
- 本地 mock model

价值：

- 不同模型后端都可以复用同一套评测流水线
- 后续扩展 Anthropic、Gemini、Bedrock 也比较容易

## 7. 安全执行层设计

生成代码在 Docker 沙箱中执行，具备：

- CPU / 内存 / PID 限制
- 只读文件系统
- 无网络
- 非 root 用户
- 执行超时终止

补充：

- EvalPlus 依赖 `numpy`
- 因此系统支持 benchmark 级别的 runtime image 配置

## 8. 指标与结果存储

已实现指标：

- pass@k
- compile error rate
- runtime error rate
- timeout rate
- test success rate

结果持久化：

- SQLite 存储实验记录
- 保存 task 级执行结果
- 保存 experiment 级指标
- 支持 leaderboard 查询

## 9. 真实 benchmark 结果

测试模型：

- `gpt-4.1-mini`

Smoke benchmark 结果：

- HumanEval 20 题：`pass@1 = 0.95`
- MBPP 20 题：`pass@1 = 0.35`
- EvalPlus 20 题：`pass@1 = 0.80`

说明：

- HumanEval 表现较强
- MBPP 明显更难，错误更多
- EvalPlus 初始结果无效，后来通过修复运行环境后恢复正常

## 10. Dashboard 展示

当前已实现页面：

- Overview
- Leaderboard
- Report
- Experiments
- Experiment Detail

展示内容包括：

- 模型对比
- benchmark 结果汇总
- 实验详情下钻
- 错误日志与生成代码展示

## 11. 关键工程问题

项目中解决的关键问题：

- 模型输出中自动提取纯代码，避免 markdown fence 导致编译失败
- OpenAI HTTPS 调用在本机证书链不完整时增加回退方案
- 将官方 benchmark 数据统一转换为内部 schema
- 为不同 benchmark 提供不同执行镜像
- 用缓存、实验记录和结构化日志保证评测可复现

## 12. 项目价值

这个项目的价值不只是“能跑 benchmark”，而是：

- 把代码模型评测做成平台化能力
- 把模型调用、执行、测试、存储、展示打通
- 为后续接更多模型和更复杂 benchmark 提供基础设施

## 13. 下一步规划

后续可以继续扩展：

- 跑全量 HumanEval / MBPP / EvalPlus
- 增加 pass@5 / pass@10
- 实现真正的 SWE-bench repo-level runner
- 增强 dashboard 图表和筛选能力
- 将 SQLite 升级为 PostgreSQL
- 增加分布式 worker 执行能力

## 14. 简历总结语句

可用于简历的一句话：

设计并实现了一个面向生产的 LLM 代码评测平台，支持 HumanEval、MBPP、EvalPlus 等 benchmark，具备多模型接入、Docker 沙箱执行、自动评分、实验追踪和可视化展示能力。
