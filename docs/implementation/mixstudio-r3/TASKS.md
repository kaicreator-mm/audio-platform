# L3 Task Packs · R3 开发 DAG
设计输入为同一规划提交的 README、PRD-L1、L2、L3、原型及 sources.json。以下每行与 HANDOFF 的公共条款合并构成一个 Task Pack。路径均相对 mixstudio/，单项只改自有范围。工作区根配置及共享锁文件统一由 A01 持有并预建后续包清单，后续新增依赖由 A01 契约负责人在新的 Builder dispatch 中独占修改，避免并行争抢。workers/ 按 L2 为 Python Worker，不属于 npm workspace；A01 预建的 npm manifest 仅 packages/*、apps/host 与 apps/web。应用仓库级 CI 变更须单列写集，本轮仅提供可调用验证脚本。

|任务与需求|前置|交付和写集|验收正反例|
|---|---|---|---|
|A01 依赖与单仓消费<br>R11|无|锁定 SDK 和 DE 的构建、打包、离线安装、public imports、消费与来源报告；预建全部后续 npm workspace manifest<br><code>package.json package-lock.json tsconfig* packages/*/package.json apps/host/package.json apps/web/package.json scripts/deps/ tests/A01/</code>|真实根节点结束且 mountMessages 挂载，缺包、错摘要和假包均失败；干净 npm ci --ignore-scripts 与 npm ls 对所有后续 workspace 无缺失 manifest、依赖或重复 SDK|
|A02 领域契约<br>R01 R02 R04 R06 R11|A01|冻结 L3 判别联合与 schema v1、三种 fixture、IPC 和事件契约，生成 Python 对照<br><code>packages/ports/ tests/A02/</code>|两端同一输入同判，空 ID、未知命令、浮点 tick、越权 scope 均拒绝|
|B01 合成模型<br>R02 R05 R07|A02|轨道、占位、剪裁、分割、复制、吸附、锁和反向编辑<br><code>packages/composition/ tests/B01/</code>|300 帧、分数帧率与多次分割无漂移，锁定写失败，撤销回原摘要|
|B02 存储与恢复<br>R06 R07 R09|A02|SQLite 迁移、事件、投影、资源库、租约与 outbox，故障注入<br><code>apps/host/db/ tests/B02/</code>|两个写者只提交一次，磁盘满无悬空引用，重启不重复计费，回滚副本可读|
|B03 Elements 消费<br>R03 R04 R11|A02|六个决策函数、消息/表单/任务图、草稿、历史和选择适配<br><code>packages/elements/ tests/B03/</code>|真实组件挂载与事件回传，跨项目不可读，继承授权失败，完成态只读|
|B04 领域包<br>R01 R04 R07 R09|A02|广告、音频、改编模板，价签、旁白、响度和图层规则，能力登记、数据选择及经验取回<br><code>packages/knowledge/ tests/B04/</code>|规则版本可追溯，缺资料显式提示，未核实配方不能激活|
|B05 文件与原音频接入<br>R08 R11|A02|DE File、Executor、probeMedia、原 audio-kernel 适配，实际读写波形与增益<br><code>workers/audio/ packages/io/ tests/B05/</code>|真实 WAV 处理，非削波样本 -6 dB 误差≤0.2 dB，拒绝越界路径与未知能力|
|B06 ReStudio 改编接入<br>R01 R08|A02|核对来源与依赖，迁移最小 Content IR 读写与目标规格转换，提供源到目标映射及许可清单<br><code>workers/restudio/ tests/B06/</code>|真实小片提取字幕或随片字幕、修订再合成，缺目标不执行，源文件摘要不变|
|B07 模型提供方<br>R04 R06 R11|A02|真实结构化 LLM、镜头生成与 TTS 端口，超时、取消、回执和用量，fixture 分离<br><code>packages/providers/ tests/B07/</code>|两份不同需求经真实配置产生不同计划，生成文件能解码，缺配置、坏响应和迟到均不伪成功|
|C01 Domain App 执行根<br>R01 R04 R11|B03 B04 B07|SDK 工作流绑定、任务拆解、区域规划与预算、人工确认、批次结算<br><code>packages/domain/ tests/C01/</code>|真实 SDK observations 可追溯，循环、越权、子成功根失败均不入库，纯手工不需模型|
|C02 局部制作<br>R06 R07|B01 B04|按字段与区间传播、复用键、候选比较与原子采纳计划<br><code>packages/impact/ tests/C02/</code>|改价只重算关联输出，替换第三镜不改两侧，冲突与过期均无部分采纳|
|C03 媒体渲染<br>R05 R08|B01 B05|编译视听合成命令、字体、音轨和代理预览，MP4/WAV 输出<br><code>workers/render/ tests/C03/</code>|J1 300 帧且音画误差≤1帧，J4 样本数精确，临时文件异常不可冒充成片|
|C04 质量与经验<br>R09 R12|B04 B05|素材、组合、交付校验，缺陷修复候选和复用报告<br><code>packages/quality/ tests/C04/</code>|不一致报价、静音、缺证据分别失败或待核；质量、耗时、实际成本或 unknown 及经验复用报告可重现，经验不会自动晋升|
|U01 R2 桌面壳与对话<br>R03 R10|B03|菜单、用户偏好、工程入口、任务搜索、固定跟随和图跳转<br><code>apps/web/shell/ tests/U01/</code>|两档分辨率无遮挡，Ctrl+K 定位，切换草稿保留，点击不建任务；R2 全部菜单与个人偏好均可操作且重开后本机恢复|
|U02 媒体编辑面<br>R02 R05 R06|B01|预览、波形、分组时间轴、占位、候选、画布直接编辑与快捷键<br><code>apps/web/editor/ tests/U02/</code>|双击文案后中文输入正确，拖动一次仅一条撤销，纯音频可定位，独听不改导出|
|U03 创建与修订<br>R01 R04 R07 R09 R10|B03 B04|三起点、计划确认、改价影响、用量、版本、素材库、混音台与质量抽屉<br><code>apps/web/flows/ tests/U03/</code>|取消不执行，锁冲突可定位，成本未知可见，错误可恢复；版本、用量、素材库、混音台、Task/Resource DAG 均使用真实投影且无演示旁路|
|I01 宿主集成<br>R01 R04 R06 R07 R08 R11|B02 B06 C01 C02 C03 C04|唯一业务写者，HTTP/SSE、IPC、SDK 与 worker 接线、恢复及权限<br><code>apps/host/src/ workers/bridge/ tests/I01/</code>|真实 API 一次计划到导出，重复及乱序幂等，断流补投影，跨工程和越权拒绝|
|I02 桌面端贯通<br>R01 R02 R03 R04 R05 R06 R07 R08 R09 R10 R11|I01 U01 U02 U03|统一前端装配和真实端点，运行指南与本地启动，移除演示旁路<br><code>apps/web/src/ apps/web/index.html scripts/start/ tests/I02/</code>|真实浏览器 J1–J6 双分辨率，刷新恢复，未完成项阻断，页面无固定样片逻辑；实际 SDK/DE 来源、执行状态与能力缺失可见，断开 SDK 或缺能力不得返回业务成功|
|V01 验收工具与基准<br>R08 R09 R11 R12|I02|实现跨域回归、同素材对照和证据采集，接入现有 Woodpecker 验证入口<br><code>tests/journeys/ benchmarks/ scripts/verify/ docs/ tests/V01/</code>|精确 SHA 全量回归，实际解码与故障对照；同素材、同模型、同需求对照记录首次预览、人工有效时长、工具次数/耗时、实际成本或 unknown、无关资源变化、事实错误和盲评偏好，未实测项显式 NOT_RUN 且清单可复现；可替换模型/工具绑定不改业务契约，缺真实供应商证据明确未通过，独立审核另行执行|

## 拆分依据
先固定消费与契约，再并行媒体、存储、Elements、领域、迁移、模型及 UI。壳层和编辑器各自对稳定端口开发，I01、I02 独占装配。全串行会让无关端口等待模型，全部并行会竞写契约并掩盖兼容问题。仅在前置已集成且具备有效 Claim 的条件下并行。V01 负责测试工具和整体验证准备，不能自签最终验收。每个节点的首个测试覆盖本行失败条件，再实现成功路径，保留失败与修复证据。因真实模型不可用时允许并行其他已就绪分支，不能把依赖缺证据改为 PASS。
