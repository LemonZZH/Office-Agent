import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Cpu,
  Eye,
  EyeOff,
  Loader2,
  PlugZap,
  Save,
  ScanEye,
  ShieldCheck,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react';
import type {
  DoctorStatus,
  ModelSettingsPayload,
  ModelTestResult,
  ProviderConfig,
} from '../types/studio';

interface SettingsModalProps {
  open: boolean;
  provider: ProviderConfig | null;
  doctor: DoctorStatus | null;
  onClose: () => void;
  onSave: (payload: ModelSettingsPayload) => Promise<void>;
  onTest: (payload: ModelSettingsPayload) => Promise<ModelTestResult>;
}

interface PresetOption {
  id: string;
  title: string;
  subtitle: string;
  badge?: string;
  mode: string;
  base_url: string;
  model: string;
  reasoner_model: string;
}

const PRESETS: PresetOption[] = [
  {
    id: 'deepseek-v3',
    title: 'DeepSeek-V3',
    subtitle: 'deepseek-chat · 工具调用快、成本极低',
    badge: '推荐默认',
    mode: 'deepseek',
    base_url: 'https://api.deepseek.com',
    model: 'deepseek-chat',
    reasoner_model: 'deepseek-reasoner',
  },
  {
    id: 'deepseek-r1',
    title: 'DeepSeek-R1',
    subtitle: 'deepseek-reasoner · 展示完整深度推理链',
    mode: 'deepseek',
    base_url: 'https://api.deepseek.com',
    model: 'deepseek-reasoner',
    reasoner_model: 'deepseek-reasoner',
  },
  {
    id: 'openai-compat',
    title: '自定义 OpenAI 兼容接口',
    subtitle: 'Qwen / Moonshot / OpenAI / Ollama / LM Studio',
    mode: 'openai',
    base_url: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    reasoner_model: 'gpt-4o',
  },
  {
    id: 'demo',
    title: '本地演示模式 Demo',
    subtitle: '零 API Key · 完整跑通 ReAct 工具链与真实渲染',
    mode: 'demo',
    base_url: 'https://api.deepseek.com',
    model: 'demo-studio-agent',
    reasoner_model: 'demo-studio-agent',
  },
];

const VISION_QUICK_MODELS = [
  {
    model: 'qwen-vl-max',
    base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    label: 'qwen-vl-max',
  },
  {
    model: 'gpt-4o-mini',
    base_url: 'https://api.openai.com/v1',
    label: 'gpt-4o-mini',
  },
  {
    model: 'gemini-2.5-flash',
    base_url: 'https://generativelanguage.googleapis.com/v1beta/openai',
    label: 'gemini-2.5-flash',
  },
] as const;

const EXPECTED_DOCTOR_ITEMS = [
  { key: 'python', label: 'Python 3' },
  { key: 'node', label: 'Node.js' },
  { key: 'pptxgenjs', label: 'pptxgenjs' },
  { key: 'libreoffice', label: 'LibreOffice' },
  { key: 'pdftoppm', label: 'Poppler (pdftoppm)' },
  { key: 'cjk_font', label: 'CJK 中文字体' },
];

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  provider,
  doctor,
  onClose,
  onSave,
  onTest,
}) => {
  const [mode, setMode] = useState<string>('deepseek');
  const [baseUrl, setBaseUrl] = useState<string>('https://api.deepseek.com');
  const [model, setModel] = useState<string>('deepseek-chat');
  const [reasonerModel, setReasonerModel] = useState<string>('deepseek-reasoner');
  const [apiKey, setApiKey] = useState<string>('');
  const [showKey, setShowKey] = useState(false);

  // Optional Visual Critic settings
  const [visionSectionOpen, setVisionSectionOpen] = useState(false);
  const [visionEnabled, setVisionEnabled] = useState<boolean>(false);
  const [visionBaseUrl, setVisionBaseUrl] = useState<string>('');
  const [visionModel, setVisionModel] = useState<string>('');
  const [visionApiKey, setVisionApiKey] = useState<string>('');
  const [showVisionKey, setShowVisionKey] = useState(false);

  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<ModelTestResult | null>(null);
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !provider) return;
    setMode(provider.mode || 'demo');
    setBaseUrl(provider.base_url || 'https://api.deepseek.com');
    setModel(provider.model || 'deepseek-chat');
    setReasonerModel(provider.reasoner_model || 'deepseek-reasoner');
    setApiKey('');
    setVisionEnabled(Boolean(provider.vision_enabled));
    setVisionBaseUrl(provider.vision_base_url || '');
    setVisionModel(provider.vision_model || '');
    setVisionApiKey('');
    setVisionSectionOpen(
      Boolean(
        provider.vision_enabled ||
          provider.vision_model ||
          provider.has_vision_api_key,
      ),
    );
    setTestResult(null);
    setSaveSuccess(null);
    setSaveError(null);
  }, [open, provider]);

  if (!open) return null;

  const applyPreset = (p: PresetOption) => {
    setMode(p.mode);
    setBaseUrl(p.base_url);
    setModel(p.model);
    setReasonerModel(p.reasoner_model);
    setTestResult(null);
    setSaveSuccess(null);
  };

  const applyVisionQuickFill = (preset: (typeof VISION_QUICK_MODELS)[number]) => {
    setVisionModel(preset.model);
    const trimmedUrl = visionBaseUrl.trim();
    const isPresetUrl = VISION_QUICK_MODELS.some((p) => p.base_url === trimmedUrl);
    if (!trimmedUrl || isPresetUrl) {
      setVisionBaseUrl(preset.base_url);
    }
    setSaveSuccess(null);
  };

  const buildPayload = (): ModelSettingsPayload => ({
    mode,
    provider: mode,
    base_url: baseUrl.trim(),
    model: model.trim(),
    reasoner_model: reasonerModel.trim(),
    ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
    vision_enabled: visionEnabled,
    vision_base_url: visionBaseUrl.trim(),
    vision_model: visionModel.trim(),
    ...(visionApiKey.trim() ? { vision_api_key: visionApiKey.trim() } : {}),
  });

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSaveError(null);
    setSaveSuccess(null);
    try {
      await onSave(buildPayload());
      setSaveSuccess('模型配置已保存到本地 runtime config');
      setApiKey('');
      setVisionApiKey('');
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    setSaveError(null);
    try {
      const res = await onTest(buildPayload());
      setTestResult(res);
    } catch (err) {
      setTestResult({
        ok: false,
        message: err instanceof Error ? err.message : '连接测试失败',
      });
    } finally {
      setTesting(false);
    }
  };

  const missingSet = new Set((doctor?.missing ?? []).map((s) => s.toLowerCase()));

  const resolveCheckOk = (key: string): boolean => {
    if (!doctor) return false;
    if (doctor.checks) {
      if (Array.isArray(doctor.checks)) {
        const hit = doctor.checks.find(
          (c) =>
            c.name.toLowerCase().includes(key) ||
            (key === 'pdftoppm' && c.name.toLowerCase().includes('poppler')),
        );
        if (hit) return hit.ok;
      } else {
        for (const [k, v] of Object.entries(doctor.checks)) {
          const lk = k.toLowerCase();
          if (lk.includes(key) || (key === 'pdftoppm' && lk.includes('poppler'))) {
            return typeof v === 'boolean' ? v : Boolean(v?.ok);
          }
        }
      }
    }
    for (const m of missingSet) {
      if (
        m.includes(key) ||
        (key === 'pdftoppm' && m.includes('poppler')) ||
        (key === 'cjk_font' && m.includes('font'))
      ) {
        return false;
      }
    }
    if (key === 'libreoffice' || key === 'pdftoppm' || key === 'cjk_font') {
      return doctor.render_ready;
    }
    return doctor.build_ready;
  };

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-xs"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-[#E7E5E0] bg-[#FAF9F6] shadow-2xl animate-studio-in"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#E7E5E0] bg-white px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#EBF3F1] text-[#255E57]">
              <Cpu className="h-4.5 w-4.5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-[#18181B]">模型与运行环境设置</h2>
              <p className="text-xs text-[#6B7280]">
                优先支持 DeepSeek V3 / R1，并兼容任意 OpenAI 协议接口与零 Key 演示模式
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#6B7280] hover:bg-[#F4F2EC] hover:text-[#18181B]"
          >
            <X className="h-4.5 w-4.5" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSave} className="flex-1 space-y-5 overflow-y-auto p-5">
          {/* 1-Click Presets */}
          <div>
            <div className="mb-2 text-xs font-semibold text-[#18181B]">一键模型预设</div>
            <div className="grid gap-2 sm:grid-cols-2">
              {PRESETS.map((p) => {
                const isSelected =
                  mode === p.mode &&
                  (p.mode === 'demo' ||
                    p.mode === 'openai' ||
                    model === p.model);
                return (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => applyPreset(p)}
                    className={`flex flex-col rounded-xl border p-3 text-left transition ${
                      isSelected
                        ? 'border-[#255E57] bg-[#EBF3F1]/55 ring-1 ring-[#255E57]/25'
                        : 'border-[#E7E5E0] bg-white hover:border-[#255E57]/40'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-[#18181B]">{p.title}</span>
                      {p.badge && (
                        <span className="rounded-full bg-[#255E57] px-2 py-0.5 text-[9.5px] font-medium text-white">
                          {p.badge}
                        </span>
                      )}
                    </div>
                    <span className="mt-1 text-[11px] text-[#6B7280]">{p.subtitle}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Connection Details */}
          <div className="space-y-3.5 rounded-2xl border border-[#E7E5E0] bg-white p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#18181B]">接口连接参数</span>
              <span className="rounded-md bg-[#FAF9F6] px-2 py-0.5 font-mono text-[10.5px] text-[#52525B] ring-1 ring-[#E7E5E0]">
                mode: {mode}
              </span>
            </div>

            {mode !== 'demo' ? (
              <>
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <label className="text-xs font-medium text-[#3F3F46]">API Key</label>
                    {provider?.has_api_key && (
                      <span className="inline-flex items-center gap-1 text-[11px] text-[#255E57]">
                        <CheckCircle2 className="h-3 w-3" />
                        服务端已配置 {provider.api_key_masked ? `(${provider.api_key_masked})` : ''}
                      </span>
                    )}
                  </div>
                  <div className="relative">
                    <input
                      type={showKey ? 'text' : 'password'}
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                      placeholder={
                        provider?.has_api_key
                          ? '留空则保持已保存的 API Key 不变'
                          : '输入 DeepSeek 或 OpenAI 兼容 API Key (sk-...)'
                      }
                      className="w-full rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] py-2 pl-3.5 pr-10 font-mono text-xs text-[#18181B] outline-none focus:border-[#255E57] focus:bg-white"
                    />
                    <button
                      type="button"
                      onClick={() => setShowKey((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#6B7280] hover:text-[#18181B]"
                    >
                      {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-[#3F3F46]">Base URL</label>
                  <input
                    type="text"
                    value={baseUrl}
                    onChange={(e) => setBaseUrl(e.target.value)}
                    placeholder="https://api.deepseek.com"
                    className="w-full rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] px-3.5 py-2 font-mono text-xs text-[#18181B] outline-none focus:border-[#255E57] focus:bg-white"
                  />
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#3F3F46]">
                      主力模型 (Model)
                    </label>
                    <input
                      type="text"
                      value={model}
                      onChange={(e) => setModel(e.target.value)}
                      placeholder="deepseek-chat"
                      className="w-full rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] px-3.5 py-2 font-mono text-xs text-[#18181B] outline-none focus:border-[#255E57] focus:bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#3F3F46]">
                      深度规划模型 (Reasoner Model)
                    </label>
                    <input
                      type="text"
                      value={reasonerModel}
                      onChange={(e) => setReasonerModel(e.target.value)}
                      placeholder="deepseek-reasoner"
                      className="w-full rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] px-3.5 py-2 font-mono text-xs text-[#18181B] outline-none focus:border-[#255E57] focus:bg-white"
                    />
                  </div>
                </div>
              </>
            ) : (
              <div className="flex items-start gap-2.5 rounded-xl bg-[#FBF1EB]/60 p-3 text-xs text-[#7C3A1D]">
                <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-[#C26B3F]" />
                <div>
                  当前选择<strong>本地演示模式 (Demo)</strong>：无需外部 API Key，Agent 依然会执行真实的 ReAct 工具链、生成真实可编辑的 PPTX / DOCX / XLSX 工程源码并调用 LibreOffice 渲染高清预览。
                </div>
              </div>
            )}
          </div>

          {/* Optional Multi-Agent Visual Critic */}
          <div className="overflow-hidden rounded-2xl border border-[#E7E5E0] bg-white">
            <button
              type="button"
              onClick={() => setVisionSectionOpen((v) => !v)}
              className="flex w-full items-center justify-between gap-2 px-4 py-3.5 text-left transition-colors hover:bg-[#FAF9F6]/80"
            >
              <div className="flex min-w-0 items-center gap-2">
                <ScanEye className="h-4 w-4 shrink-0 text-[#255E57]" />
                <span className="truncate text-xs font-semibold text-[#18181B]">
                  可选：多模态视觉审查官（Visual Critic）
                </span>
                {visionEnabled && (
                  <span className="rounded-full bg-[#EBF3F1] px-2 py-0.5 text-[10px] font-medium text-[#255E57]">
                    默认开启
                  </span>
                )}
                {visionModel.trim() && (
                  <span className="hidden rounded bg-[#FAF9F6] px-1.5 py-0.5 font-mono text-[10px] text-[#52525B] ring-1 ring-[#E7E5E0] sm:inline">
                    {visionModel.trim()}
                  </span>
                )}
              </div>
              {visionSectionOpen ? (
                <ChevronDown className="h-4 w-4 shrink-0 text-[#6B7280]" />
              ) : (
                <ChevronRight className="h-4 w-4 shrink-0 text-[#6B7280]" />
              )}
            </button>

            {visionSectionOpen && (
              <div className="space-y-3.5 border-t border-[#E7E5E0] p-4">
                <p className="rounded-xl border border-[#E7E5E0]/90 bg-[#FAF9F6] px-3 py-2.5 text-[11.5px] leading-relaxed text-[#52525B]">
                  默认纯 DeepSeek + 本地启发式审图即可运行；如配置支持视觉的模型（如 Qwen-VL / Gemini / GPT-4o / 本地 LM Studio VLM），渲染后将由独立审片 Agent 自动巡检排版与配色并驱动自修复。
                </p>

                {/* Default Toggle Switch */}
                <div className="flex items-center justify-between rounded-xl border border-[#E7E5E0] bg-[#FAF9F6]/65 px-3.5 py-2.5">
                  <div>
                    <div className="text-xs font-semibold text-[#18181B]">
                      默认开启视觉审查官
                    </div>
                    <div className="mt-0.5 text-[11px] text-[#6B7280]">
                      开启后，新会话默认激活对话栏「视觉审片」开关（也可随时单轮切换）
                    </div>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={visionEnabled}
                    onClick={() => setVisionEnabled((v) => !v)}
                    className={`relative inline-flex h-5.5 w-10 shrink-0 items-center rounded-full transition-colors ${
                      visionEnabled ? 'bg-[#255E57]' : 'bg-[#D4D4D8]'
                    }`}
                  >
                    <span
                      className={`inline-block h-4 w-4 transform rounded-full bg-white shadow-xs transition-transform ${
                        visionEnabled ? 'translate-x-5' : 'translate-x-1'
                      }`}
                    />
                  </button>
                </div>

                {/* Vision Base URL */}
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#3F3F46]">
                    Vision Base URL
                  </label>
                  <input
                    type="text"
                    value={visionBaseUrl}
                    onChange={(e) => setVisionBaseUrl(e.target.value)}
                    placeholder="https://dashscope.aliyuncs.com/compatible-mode/v1 或 http://127.0.0.1:1234/v1"
                    className="w-full rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] px-3.5 py-2 font-mono text-xs text-[#18181B] outline-none focus:border-[#255E57] focus:bg-white"
                  />
                </div>

                {/* Vision Model + 1-Click Quick Fill Pills */}
                <div>
                  <div className="mb-1 flex flex-wrap items-center justify-between gap-1.5">
                    <label className="text-xs font-medium text-[#3F3F46]">
                      Vision Model
                    </label>
                    <div className="flex flex-wrap items-center gap-1">
                      <span className="text-[10.5px] text-[#6B7280]">一键填入:</span>
                      {VISION_QUICK_MODELS.map((preset) => {
                        const active = visionModel.trim() === preset.model;
                        return (
                          <button
                            key={preset.model}
                            type="button"
                            onClick={() => applyVisionQuickFill(preset)}
                            className={`rounded-md border px-1.5 py-0.5 font-mono text-[10.5px] transition ${
                              active
                                ? 'border-[#255E57] bg-[#EBF3F1] font-medium text-[#1F4E48]'
                                : 'border-[#E7E5E0] bg-[#FAF9F6] text-[#52525B] hover:border-[#255E57]/40 hover:text-[#255E57]'
                            }`}
                          >
                            {preset.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                  <input
                    type="text"
                    value={visionModel}
                    onChange={(e) => setVisionModel(e.target.value)}
                    placeholder="留空则使用本地 Pillow 启发式审图；如 qwen-vl-max / gpt-4o-mini / gemini-2.5-flash"
                    className="w-full rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] px-3.5 py-2 font-mono text-xs text-[#18181B] outline-none focus:border-[#255E57] focus:bg-white"
                  />
                </div>

                {/* Vision API Key */}
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <label className="text-xs font-medium text-[#3F3F46]">Vision API Key</label>
                    {provider?.has_vision_api_key && (
                      <span className="inline-flex items-center gap-1 text-[11px] text-[#255E57]">
                        <CheckCircle2 className="h-3 w-3" />
                        服务端已配置{' '}
                        {provider.vision_api_key_masked
                          ? `(${provider.vision_api_key_masked})`
                          : ''}
                      </span>
                    )}
                  </div>
                  <div className="relative">
                    <input
                      type={showVisionKey ? 'text' : 'password'}
                      value={visionApiKey}
                      onChange={(e) => setVisionApiKey(e.target.value)}
                      placeholder={
                        provider?.has_vision_api_key
                          ? '留空则保持已保存的 Vision API Key 不变'
                          : '可选：输入视觉模型 API Key（本地 LM Studio / Ollama 可留空）'
                      }
                      className="w-full rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] py-2 pl-3.5 pr-10 font-mono text-xs text-[#18181B] outline-none focus:border-[#255E57] focus:bg-white"
                    />
                    <button
                      type="button"
                      onClick={() => setShowVisionKey((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#6B7280] hover:text-[#18181B]"
                    >
                      {showVisionKey ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Feedback Banners & Save/Test Actions */}
          <div className="space-y-3">
            {testResult && (
              <div
                className={`flex items-start gap-2 rounded-xl border px-3 py-2.5 text-xs ${
                  testResult.ok
                    ? 'border-[#C7DDD8] bg-[#EBF3F1] text-[#1F4E48]'
                    : 'border-red-200 bg-red-50 text-red-700'
                }`}
              >
                {testResult.ok ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                ) : (
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                )}
                <div className="min-w-0">
                  <div className="font-medium">
                    {testResult.message}
                    {typeof testResult.latency_ms === 'number' && (
                      <span className="ml-2 font-mono text-[11px] opacity-80">
                        ({testResult.latency_ms}ms)
                      </span>
                    )}
                  </div>
                  {testResult.detail && (
                    <div className="mt-0.5 break-all font-mono text-[11px] opacity-85">
                      {testResult.detail}
                    </div>
                  )}
                </div>
              </div>
            )}

            {saveSuccess && (
              <div className="flex items-center gap-2 rounded-xl border border-[#C7DDD8] bg-[#EBF3F1] px-3 py-2 text-xs text-[#1F4E48]">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                {saveSuccess}
              </div>
            )}

            {saveError && (
              <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                <AlertCircle className="h-4 w-4 shrink-0" />
                {saveError}
              </div>
            )}

            {/* Action Buttons */}
            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                disabled={testing}
                onClick={handleTest}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E7E5E0] bg-white px-3.5 py-2 text-xs font-medium text-[#18181B] hover:bg-[#FAF9F6] disabled:opacity-50"
              >
                {testing ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <PlugZap className="h-3.5 w-3.5 text-[#C26B3F]" />
                )}
                测试连接
              </button>
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#255E57] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1D4B45] disabled:opacity-50"
              >
                {saving ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Save className="h-3.5 w-3.5" />
                )}
                保存配置
              </button>
            </div>
          </div>

          {/* Environment Doctor */}
          <div className="rounded-2xl border border-[#E7E5E0] bg-white p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Wrench className="h-4 w-4 text-[#255E57]" />
                <span className="text-xs font-semibold text-[#18181B]">
                  环境自检 Doctor（编译与渲染管线）
                </span>
              </div>
              {doctor && (
                <div className="flex items-center gap-1.5 text-[11px]">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium ${
                      doctor.build_ready
                        ? 'bg-[#EBF3F1] text-[#255E57]'
                        : 'bg-amber-50 text-amber-700'
                    }`}
                  >
                    <ShieldCheck className="h-3 w-3" />
                    构建 {doctor.build_ready ? '就绪' : '受限'}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium ${
                      doctor.render_ready
                        ? 'bg-[#EBF3F1] text-[#255E57]'
                        : 'bg-amber-50 text-amber-700'
                    }`}
                  >
                    渲染 {doctor.render_ready ? '就绪' : '受限'}
                  </span>
                </div>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {EXPECTED_DOCTOR_ITEMS.map((item) => {
                const ok = resolveCheckOk(item.key);
                return (
                  <div
                    key={item.key}
                    className={`flex items-center justify-between rounded-lg border px-2.5 py-2 text-xs ${
                      ok
                        ? 'border-[#E7E5E0] bg-[#FAF9F6] text-[#27272A]'
                        : 'border-amber-200 bg-amber-50/70 text-amber-800'
                    }`}
                  >
                    <span className="truncate font-medium">{item.label}</span>
                    {ok ? (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#255E57]" />
                    ) : (
                      <AlertCircle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                    )}
                  </div>
                );
              })}
            </div>

            {doctor && doctor.missing && doctor.missing.length > 0 && (
              <div className="mt-2.5 rounded-lg bg-amber-50 px-3 py-2 text-[11px] text-amber-800">
                缺少依赖: <span className="font-mono">{doctor.missing.join(', ')}</span>
              </div>
            )}
          </div>
        </form>
      </div>
    </div>
  );
};
