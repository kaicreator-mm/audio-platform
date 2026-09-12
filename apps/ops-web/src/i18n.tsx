import { createContext, useContext, useMemo, useState } from "react";

export type Locale = "en" | "zh";

type Messages = Record<string, string>;

const messages: Record<Locale, Messages> = {
  en: {
    "language.label": "Language",
    "language.english": "English",
    "language.chinese": "中文",
    "language.switchTo": "Switch to {locale}",
    "nav.overview": "Overview",
    "nav.library": "Library",
    "nav.jobs": "Jobs",
    "nav.operators": "Operators",
    "nav.operations": "Operations",
    "nav.activity": "Activity",
    "nav.evaluation": "Evaluation",
    "nav.evidence": "Evidence",
    "nav.benchmarks": "Benchmarks",
    "nav.generation": "Generation",
    "nav.harness": "Harness",
    "nav.qc": "QC workbench",
    "nav.performers": "Performers",
    "nav.performanceOrders": "Performance orders",
    "nav.overviewLocal": "Overview",
    "nav.libraryLocal": "Songs",
    "nav.jobsLocal": "Work queue",
    "nav.operatorsLocal": "People",
    "nav.operationsLocal": "Lineage",
    "nav.activityLocal": "Trace",
    "nav.evaluationLocal": "Evaluation",
    "nav.evidenceLocal": "Provenance",
    "nav.benchmarksLocal": "Benchmarks",
    "nav.generationLocal": "MiniMax",
    "nav.harnessLocal": "Registry",
    "nav.qcLocal": "Quality checks",
    "nav.performersLocal": "Task queue",
    "nav.performanceOrdersLocal": "Recording",
    "shell.primaryNavigation": "Primary navigation",
    "shell.toggleCompact": "Toggle compact navigation",
    "shell.signOut": "Sign out",
    "shell.memorySession": "memory session",
    "shell.eyebrow": "MM / Burmese music operations",
    "shell.protected": "local network · protected",
    "shell.operatorSession": "operator session",
    "shell.signedOut": "signed out",
    "login.kicker": "MM STUDIO / PRIVATE ACCESS",
    "login.title": "Listen closer.",
    "login.subtitle": "Work locally.",
    "login.copy": "The operator console runs inside the studio network. Your bearer token stays in this tab's memory and disappears when you sign out.",
    "login.token": "Operator token",
    "login.placeholder": "32+ character token",
    "login.verifying": "Verifying…",
    "login.enter": "Enter studio",
    "login.verifyError": "Could not verify this token",
    "login.internalOnly": "internal only",
    "login.noCloud": "no cloud sessions",
    "page.system.title": "Studio pulse",
    "page.system.copy": "One private room for source audio, analysis, and the work around it.",
    "page.songs.title": "Song room",
    "page.songs.copy": "Source audio from the authorized MM folder, indexed without touching the originals.",
    "page.songs.scan": "Scan MM folder",
    "page.songs.indexing": "Indexing…",
    "page.songs.search": "Search",
    "page.songs.searchPlaceholder": "Search title or filename",
    "page.songs.create": "Create song",
    "page.songs.creating": "Creating…",
    "page.songs.titleLabel": "Song title",
    "page.operations.title": "Transform operations",
    "page.operations.copy": "Gated transforms keep one immutable output and labelled inputs in the version graph.",
    "page.operations.refresh": "Refresh lineage",
    "page.activities.title": "Activity timeline",
    "page.activities.copy": "Append-only actions and analysis events are scoped to a song.",
    "page.evals.title": "Evaluation runs",
    "page.evals.copy": "Run records are structural; real ratings and pass decisions remain human evidence.",
    "page.evidence.title": "Evidence ledger",
    "page.evidence.copy": "Immutable evidence is shown only when its exact source and hash are available.",
    "page.benchmarks.title": "Benchmark profiles",
    "page.benchmarks.copy": "Profiles stay unknown until a measured evidence bundle is loaded.",
    "page.generation.title": "Generation request",
    "page.generation.copy": "Queue a provider request with an explicit evidence binding. Execution remains fail-closed until the configured gates are accepted.",
    "page.generation.songId": "Song ID",
    "page.generation.prompt": "Prompt",
    "page.generation.promptPlaceholder": "Describe the Burmese music generation…",
    "page.generation.evidenceKey": "Evidence key",
    "page.generation.submit": "Queue generation",
    "page.generation.submitting": "Queueing…",
    "page.generation.queued": "Job {job} queued.",
    "page.generation.error": "Could not queue generation",
    "page.harness.title": "Harness registry",
    "page.harness.copy": "Versioned processing harnesses with their alias pointers: active, shadow and candidate stay separate until a guarded promotion moves them.",
    "page.harness.refresh": "Refresh registry",
    "page.harness.search": "Search harness packages",
    "page.harness.searchPlaceholder": "Search name, id or purpose",
    "page.harness.packageCount": "{count} packages",
    "page.harness.filteredCount": "{count} of {total} packages",
    "page.harness.versionCount": "{count} versions",
    "page.qc.title": "QC workbench",
    "page.qc.copy": "Review submitted observations. No quality decision is inferred by the console.",
    "page.qc.version": "Version ID",
    "page.qc.load": "Load QC",
    "page.qc.empty": "No QC observations for this version.",
    "page.performers.title": "Performer tasks",
    "page.performers.copy": "Durable work items are shown with their explicit rights-evidence reference.",
    "page.performers.empty": "No performer tasks have been created.",
    "page.performanceOrders.title": "Performance orders",
    "page.performanceOrders.copy": "Track explicit human recording assignments without inferring synthetic sources.",
    "page.performanceOrders.loading": "Loading performance orders…",
    "page.performanceOrders.empty": "No performance orders have been created.",
    "page.performanceOrders.back": "Performance orders",
  },
  zh: {
    "language.label": "语言",
    "language.english": "English",
    "language.chinese": "中文",
    "language.switchTo": "切换为{locale}",
    "nav.overview": "概览",
    "nav.library": "歌曲库",
    "nav.jobs": "作业",
    "nav.operators": "操作员",
    "nav.operations": "操作记录",
    "nav.activity": "活动",
    "nav.evaluation": "评测",
    "nav.evidence": "证据",
    "nav.benchmarks": "基准",
    "nav.generation": "生成",
    "nav.harness": "Harness 工作台",
    "nav.qc": "QC 工作台",
    "nav.performers": "表演者",
    "nav.performanceOrders": "表演订单",
    "nav.overviewLocal": "概览",
    "nav.libraryLocal": "歌曲",
    "nav.jobsLocal": "任务队列",
    "nav.operatorsLocal": "人员",
    "nav.operationsLocal": "血缘",
    "nav.activityLocal": "追踪",
    "nav.evaluationLocal": "评测",
    "nav.evidenceLocal": "溯源",
    "nav.benchmarksLocal": "基准",
    "nav.generationLocal": "MiniMax",
    "nav.harnessLocal": "注册表",
    "nav.qcLocal": "质量检查",
    "nav.performersLocal": "任务队列",
    "nav.performanceOrdersLocal": "录音",
    "shell.primaryNavigation": "主导航",
    "shell.toggleCompact": "切换紧凑导航",
    "shell.signOut": "退出登录",
    "shell.memorySession": "内存会话",
    "shell.eyebrow": "MM / 缅甸歌曲运营",
    "shell.protected": "内网 · 已保护",
    "shell.operatorSession": "操作员会话",
    "shell.signedOut": "未登录",
    "login.kicker": "MM STUDIO / 内部访问",
    "login.title": "听得更近。",
    "login.subtitle": "本地工作。",
    "login.copy": "操作台仅运行在工作室内网。Bearer token 只保留在当前标签页内存中，退出后立即清除。",
    "login.token": "操作员令牌",
    "login.placeholder": "至少 32 个字符",
    "login.verifying": "验证中…",
    "login.enter": "进入工作室",
    "login.verifyError": "无法验证令牌",
    "login.internalOnly": "仅限内网",
    "login.noCloud": "无云端会话",
    "page.system.title": "系统状态",
    "page.system.copy": "一个用于源音频、分析及相关工作的私有工作室。",
    "page.songs.title": "歌曲库",
    "page.songs.copy": "索引已授权 MM 文件夹中的源音频，不触碰原始文件。",
    "page.songs.scan": "扫描 MM 文件夹",
    "page.songs.indexing": "索引中…",
    "page.songs.search": "搜索",
    "page.songs.searchPlaceholder": "搜索标题或文件名",
    "page.songs.create": "创建歌曲",
    "page.songs.creating": "创建中…",
    "page.songs.titleLabel": "歌曲标题",
    "page.operations.title": "变换操作",
    "page.operations.copy": "受控变换在版本图中保持单一不可变输出及带标签的输入。",
    "page.operations.refresh": "刷新血缘",
    "page.activities.title": "活动时间线",
    "page.activities.copy": "只追加的操作和分析事件按歌曲隔离。",
    "page.evals.title": "评测运行",
    "page.evals.copy": "运行记录是结构化的；真实评分和通过决定仍属于人工证据。",
    "page.evidence.title": "证据台账",
    "page.evidence.copy": "只有在可获得精确来源和哈希时才显示不可变证据。",
    "page.benchmarks.title": "基准配置",
    "page.benchmarks.copy": "加载经过测量的证据包后，配置才会脱离未知状态。",
    "page.generation.title": "生成请求",
    "page.generation.copy": "提交带有明确证据绑定的 provider 请求。配置的 Gate 通过前，执行会保持 fail-closed。",
    "page.generation.songId": "歌曲 ID",
    "page.generation.prompt": "提示词",
    "page.generation.promptPlaceholder": "描述缅甸语歌曲生成内容……",
    "page.generation.evidenceKey": "证据键",
    "page.generation.submit": "提交生成",
    "page.generation.submitting": "提交中……",
    "page.generation.queued": "任务 {job} 已排队。",
    "page.generation.error": "无法提交生成任务",
    "page.harness.title": "Harness 注册表",
    "page.harness.copy": "带版本的处理 Harness 及其别名指针：active、shadow、candidate 各自独立，直到受控晋升移动它们。",
    "page.harness.refresh": "刷新注册表",
    "page.harness.search": "搜索 Harness 包",
    "page.harness.searchPlaceholder": "搜索名称、ID 或用途",
    "page.harness.packageCount": "{count} 个包",
    "page.harness.filteredCount": "{total} 个包中的 {count} 个",
    "page.harness.versionCount": "{count} 个版本",
    "page.qc.title": "QC 工作台",
    "page.qc.copy": "查看已提交的观察结果。控制台不会推断质量结论。",
    "page.qc.version": "版本 ID",
    "page.qc.load": "加载 QC",
    "page.qc.empty": "此版本暂无 QC 观察结果。",
    "page.performers.title": "表演者任务",
    "page.performers.copy": "显示带有明确权利证据引用的持久化工作项。",
    "page.performers.empty": "尚未创建表演者任务。",
    "page.performanceOrders.title": "表演订单",
    "page.performanceOrders.copy": "跟踪明确的人声录音分配，不推断合成声源。",
    "page.performanceOrders.loading": "正在加载表演订单……",
    "page.performanceOrders.empty": "尚未创建表演订单。",
    "page.performanceOrders.back": "表演订单",
  },
};

type I18nContextValue = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: string, values?: Record<string, string>) => string;
};

const I18nContext = createContext<I18nContextValue | null>(null);

function readInitialLocale(): Locale {
  if (typeof window === "undefined") return "en";
  // jsdom and other embedded runtimes can expose `window` without a working
  // storage implementation; the default locale must survive that (P0-15).
  const storage = window.localStorage;
  if (!storage) return "en";
  const stored = storage.getItem("mm-studio-locale");
  return stored === "zh" || stored === "en" ? stored : "en";
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(readInitialLocale);
  const setLocale = (next: Locale) => {
    setLocaleState(next);
    // Same storage-availability discipline as readInitialLocale: some embedded
    // runtimes expose `window` without a working storage implementation.
    const storage = typeof window !== "undefined" ? window.localStorage : undefined;
    if (storage) storage.setItem("mm-studio-locale", next);
    document.documentElement.lang = next === "zh" ? "zh-CN" : "en";
  };
  const value = useMemo<I18nContextValue>(() => ({
    locale,
    setLocale,
    t: (key, values = {}) => {
      const template = messages[locale][key] ?? messages.en[key] ?? key;
      return Object.entries(values).reduce((result, [name, replacement]) => result.replace(`{${name}}`, replacement), template);
    },
  }), [locale]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  return useContext(I18nContext) ?? {
    locale: "en",
    setLocale: () => undefined,
    t: (key, values = {}) => Object.entries(values).reduce(
      (result, [name, replacement]) => result.replace(`{${name}}`, replacement),
      messages.en[key] ?? key,
    ),
  };
}

export function LanguageSwitcher() {
  const { locale, setLocale, t } = useI18n();
  const next: Locale = locale === "en" ? "zh" : "en";
  const nextLabel = next === "zh" ? t("language.chinese") : t("language.english");
  return (
    <button
      className="quiet-button language-switcher"
      type="button"
      onClick={() => setLocale(next)}
      aria-label={t("language.switchTo", { locale: nextLabel })}
      title={t("language.switchTo", { locale: nextLabel })}
    >
      {locale === "en" ? "中文" : "EN"}
    </button>
  );
}
