import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  PlugZap,
  Save,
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
  label: string;
  mode: string;
  base_url: string;
  model: string;
  reasoner_model: string;
}

const PRESETS: PresetOption[] = [
  {
    id: 'deepseek-v3',
    label: 'DeepSeek-V3',
    mode: 'deepseek',
    base_url: 'https://api.deepseek.com',
    model: 'deepseek-chat',
    reasoner_model: 'deepseek-reasoner',
  },
  {
    id: 'deepseek-r1',
    label: 'DeepSeek-R1',
    mode: 'deepseek',
    base_url: 'https://api.deepseek.com',
    model: 'deepseek-reasoner',
    reasoner_model: 'deepseek-reasoner',
  },
  {
    id: 'openai-compat',
    label: 'OpenAI 兼容',
    mode: 'openai',
    base_url: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    reasoner_model: 'gpt-4o',
  },
  {
    id: 'demo',
    label: '本地 Demo',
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

type SettingsTab = 'model' | 'vision_env';

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  provider,
  doctor,
  onClose,
  onSave,
  onTest,
}) => {
  const [activeTab, setActiveTab] = useState<SettingsTab>('model');
  const [mode, setMode] = useState<string>('deepseek');
  const [baseUrl, setBaseUrl] = useState<string>('https://api.deepseek.com');
  const [model, setModel] = useState<string>('deepseek-chat');
  const [reasonerModel, setReasonerModel] = useState<string>('deepseek-reasoner');
  const [apiKey, setApiKey] = useState<string>('');
  const [showKey, setShowKey] = useState(false);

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
    setTestResult(null);
    setSaveSuccess(null);
    setSaveError(null);
  }, [open, provider]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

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
      setSaveSuccess('模型配置已保存');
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
      role="dialog"
      aria-modal="true"
      aria-label="模型与运行环境设置"
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
    >
      <button
        type="button"
        aria-label="关闭设置弹窗"
        onClick={onClose}
        className="fixed inset-0 bg-black/40 backdrop-blur-[1px]"
      />
      <div className="relative z-10 flex max-h-[88vh] w-full max-w-[580px] flex-col overflow-hidden rounded-2xl bg-white shadow-[0_24px_64px_-16px_rgba(15,17,21,0.3),0_0_0_1px_rgba(15,17,21,0.08)] animate-modal-in motion-reduce:animate-none">
        {/* Clean Header + Inline Segmented Tabs (Stacks gracefully on 390px mobile) */}
        <div className="border-b border-black/[0.08] px-4 py-3 sm:px-5 sm:py-3.5">
          <div className="flex items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2.5 sm:gap-4">
              <h2 className="text-[14.5px] font-semibold tracking-[-0.015em] text-[#0F1115]">
                偏好设置
              </h2>
              <div className="inline-flex rounded-lg bg-[#F3F4F6] p-0.5 text-[12px]">
                <button
                  type="button"
                  onClick={() => setActiveTab('model')}
                  className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                    activeTab === 'model'
                      ? 'bg-white text-[#0F1115] shadow-[0_1px_2px_rgba(15,17,21,0.08)]'
                      : 'text-[#525866] hover:text-[#0F1115]'
                  }`}
                >
                  模型接口
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab('vision_env')}
                  className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                    activeTab === 'vision_env'
                      ? 'bg-white text-[#0F1115] shadow-[0_1px_2px_rgba(15,17,21,0.08)]'
                      : 'text-[#525866] hover:text-[#0F1115]'
                  }`}
                >
                  视觉审片与环境
                </button>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="关闭设置"
              className="shrink-0 rounded-md p-1.5 text-[#525866] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <form onSubmit={handleSave} className="flex min-h-0 flex-1 flex-col">
          <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
            {activeTab === 'model' ? (
              <>
                {/* Flat Segmented Provider Preset */}
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-[12px] font-medium text-[#373C47]">服务预设</span>
                    <span className="font-mono text-[11px] text-[#868C98]">mode: {mode}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5 rounded-xl bg-[#F3F4F6] p-1 sm:grid-cols-4">
                    {PRESETS.map((p) => {
                      const isSelected =
                        mode === p.mode &&
                        (p.mode === 'demo' || p.mode === 'openai' || model === p.model);
                      return (
                        <button
                          key={p.id}
                          type="button"
                          onClick={() => applyPreset(p)}
                          className={`rounded-lg px-2.5 py-1.5 text-[12px] font-medium transition-colors ${
                            isSelected
                              ? 'bg-white text-[#0F1115] shadow-[0_1px_2px_rgba(15,17,21,0.1)]'
                              : 'text-[#525866] hover:text-[#0F1115]'
                          }`}
                        >
                          {p.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {mode !== 'demo' ? (
                  <div className="space-y-4">
                    <div>
                      <label htmlFor="settings-base-url" className="mb-1.5 block text-[12px] font-medium text-[#373C47]">
                        Base URL
                      </label>
                      <input
                        id="settings-base-url"
                        aria-label="Base URL"
                        type="text"
                        value={baseUrl}
                        onChange={(e) => setBaseUrl(e.target.value)}
                        placeholder="https://api.deepseek.com"
                        className="w-full rounded-lg border border-black/[0.11] bg-white px-3 py-2 font-mono text-[12px] text-[#0F1115] transition-colors focus:border-[#0F1115] focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
                      />
                    </div>

                    <div>
                      <div className="mb-1.5 flex items-center justify-between">
                        <label htmlFor="settings-api-key" className="text-[12px] font-medium text-[#373C47]">
                          API Key
                        </label>
                        {provider?.has_api_key && (
                          <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#047857]">
                            <CheckCircle2 className="h-3 w-3" />
                            已保存 {provider.api_key_masked ? `(${provider.api_key_masked})` : ''}
                          </span>
                        )}
                      </div>
                      <div className="relative">
                        <input
                          id="settings-api-key"
                          aria-label="API Key"
                          type={showKey ? 'text' : 'password'}
                          value={apiKey}
                          onChange={(e) => setApiKey(e.target.value)}
                          placeholder={
                            provider?.has_api_key
                              ? '留空则保持已保存的 API Key 不变'
                              : '输入 DeepSeek 或 OpenAI 兼容 API Key (sk-...)'
                          }
                          className="w-full rounded-lg border border-black/[0.11] bg-white py-2 pl-3 pr-9 font-mono text-[12px] text-[#0F1115] transition-colors focus:border-[#0F1115] focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
                        />
                        <button
                          type="button"
                          aria-label={showKey ? '隐藏 API Key' : '显示 API Key'}
                          onClick={() => setShowKey((v) => !v)}
                          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#868C98] hover:text-[#0F1115]"
                        >
                          {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                        </button>
                      </div>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label htmlFor="settings-model" className="mb-1.5 block text-[12px] font-medium text-[#373C47]">
                          主力模型
                        </label>
                        <input
                          id="settings-model"
                          aria-label="主力模型"
                          type="text"
                          value={model}
                          onChange={(e) => setModel(e.target.value)}
                          placeholder="deepseek-chat"
                          className="w-full rounded-lg border border-black/[0.11] bg-white px-3 py-2 font-mono text-[12px] text-[#0F1115] transition-colors focus:border-[#0F1115] focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
                        />
                      </div>
                      <div>
                        <label htmlFor="settings-reasoner-model" className="mb-1.5 block text-[12px] font-medium text-[#373C47]">
                          深度规划模型 (R1)
                        </label>
                        <input
                          id="settings-reasoner-model"
                          aria-label="深度规划模型"
                          type="text"
                          value={reasonerModel}
                          onChange={(e) => setReasonerModel(e.target.value)}
                          placeholder="deepseek-reasoner"
                          className="w-full rounded-lg border border-black/[0.11] bg-white px-3 py-2 font-mono text-[12px] text-[#0F1115] transition-colors focus:border-[#0F1115] focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
                        />
                      </div>
                    </div>
                  </div>
                ) : (
                  <p className="rounded-lg bg-[#F7F7F8] px-3.5 py-3 text-[12.5px] leading-relaxed text-[#525866]">
                    本地演示模式无需外部 API Key，仍会执行真实 PPTX / DOCX / XLSX 编译器与 LibreOffice 渲染流程。
                  </p>
                )}
              </>
            ) : (
              /* TAB 2: VISION CRITIC & ENVIRONMENT DOCTOR */
              <div className="space-y-5">
                {/* Visual Critic Settings */}
                <div className="space-y-3.5">
                  <div className="flex items-center justify-between gap-4 border-b border-black/[0.07] pb-3">
                    <div>
                      <div className="text-[13px] font-medium text-[#0F1115]">
                        多模态视觉审查官 (VLM)
                      </div>
                      <div className="mt-0.5 text-[11.5px] text-[#868C98]">
                        渲染后自动巡检排版与配色；留空时自动使用本地启发式审图
                      </div>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-label="默认开启视觉审查官"
                      aria-checked={visionEnabled}
                      onClick={() => setVisionEnabled((v) => !v)}
                      className={`relative inline-flex h-5.5 w-10 shrink-0 items-center rounded-full transition-colors ${
                        visionEnabled ? 'bg-[#0F1115]' : 'bg-black/[0.16]'
                      }`}
                    >
                      <span
                        className={`inline-block h-4 w-4 transform rounded-full bg-white shadow-xs transition-transform ${
                          visionEnabled ? 'translate-x-5' : 'translate-x-1'
                        }`}
                      />
                    </button>
                  </div>

                  <div>
                    <label htmlFor="settings-vision-base-url" className="mb-1.5 block text-[12px] font-medium text-[#373C47]">
                      Vision Base URL
                    </label>
                    <input
                      id="settings-vision-base-url"
                      aria-label="Vision Base URL"
                      type="text"
                      value={visionBaseUrl}
                      onChange={(e) => setVisionBaseUrl(e.target.value)}
                      placeholder="http://192.168.1.253:12345/v1 或 https://dashscope.aliyuncs.com/compatible-mode/v1"
                      className="w-full rounded-lg border border-black/[0.11] bg-white px-3 py-2 font-mono text-[12px] text-[#0F1115] focus:border-[#0F1115] focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
                    />
                  </div>

                  <div>
                    <div className="mb-1.5 flex flex-wrap items-center justify-between gap-1.5">
                      <label htmlFor="settings-vision-model" className="text-[12px] font-medium text-[#373C47]">
                        Vision Model
                      </label>
                      <div className="flex items-center gap-2 text-[11px]">
                        {VISION_QUICK_MODELS.map((preset) => (
                          <button
                            key={preset.model}
                            type="button"
                            onClick={() => applyVisionQuickFill(preset)}
                            className={`font-mono transition-colors ${
                              visionModel.trim() === preset.model
                                ? 'font-semibold text-[#1D4ED8]'
                                : 'text-[#868C98] hover:text-[#0F1115]'
                            }`}
                          >
                            {preset.label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <input
                      id="settings-vision-model"
                      aria-label="Vision Model"
                      type="text"
                      value={visionModel}
                      onChange={(e) => setVisionModel(e.target.value)}
                      placeholder="如 qwen2.5-vl-7b-instruct / qwen-vl-max / gpt-4o-mini"
                      className="w-full rounded-lg border border-black/[0.11] bg-white px-3 py-2 font-mono text-[12px] text-[#0F1115] focus:border-[#0F1115] focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
                    />
                  </div>

                  <div>
                    <div className="mb-1.5 flex items-center justify-between">
                      <label htmlFor="settings-vision-api-key" className="text-[12px] font-medium text-[#373C47]">
                        Vision API Key
                      </label>
                      {provider?.has_vision_api_key && (
                        <span className="font-mono text-[11px] text-[#047857]">
                          已保存 {provider.vision_api_key_masked ? `(${provider.vision_api_key_masked})` : ''}
                        </span>
                      )}
                    </div>
                    <div className="relative">
                      <input
                        id="settings-vision-api-key"
                        aria-label="Vision API Key"
                        type={showVisionKey ? 'text' : 'password'}
                        value={visionApiKey}
                        onChange={(e) => setVisionApiKey(e.target.value)}
                        placeholder={
                          provider?.has_vision_api_key
                            ? '留空保持不变'
                            : '本地 LM Studio / Ollama 可留空'
                        }
                        className="w-full rounded-lg border border-black/[0.11] bg-white py-2 pl-3 pr-9 font-mono text-[12px] text-[#0F1115] focus:border-[#0F1115] focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
                      />
                      <button
                        type="button"
                        aria-label={showVisionKey ? '隐藏 Vision API Key' : '显示 Vision API Key'}
                        onClick={() => setShowVisionKey((v) => !v)}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#868C98] hover:text-[#0F1115]"
                      >
                        {showVisionKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    </div>
                  </div>
                </div>

                {/* Compact Environment Doctor Table */}
                <div className="border-t border-black/[0.08] pt-4">
                  <div className="mb-2.5 flex items-center justify-between">
                    <span className="text-[12.5px] font-semibold text-[#0F1115]">编译与渲染环境</span>
                    {doctor && (
                      <span className="font-mono text-[11px] text-[#047857]">
                        构建 {doctor.build_ready ? '就绪' : '受限'} · 渲染 {doctor.render_ready ? '就绪' : '受限'}
                      </span>
                    )}
                  </div>
                  <div className="grid grid-cols-2 gap-x-6 gap-y-2 text-[12px] sm:grid-cols-3">
                    {EXPECTED_DOCTOR_ITEMS.map((item) => {
                      const ok = resolveCheckOk(item.key);
                      return (
                        <div key={item.key} className="flex items-center justify-between gap-2 py-0.5">
                          <span className="truncate text-[#373C47]">{item.label}</span>
                          {ok ? (
                            <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#047857]" />
                          ) : (
                            <AlertCircle className="h-3.5 w-3.5 shrink-0 text-[#C2410C]" />
                          )}
                        </div>
                      );
                    })}
                  </div>
                  {doctor && doctor.missing && doctor.missing.length > 0 && (
                    <div className="mt-2 font-mono text-[11px] text-[#C2410C]">
                      缺少依赖: {doctor.missing.join(', ')}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Status Feedback */}
            {testResult && (
              <div
                className={`flex items-start gap-2 rounded-lg px-3 py-2 text-[12px] ${
                  testResult.ok
                    ? 'bg-[#ECFDF5] text-[#065F46]'
                    : 'bg-red-50 text-red-700'
                }`}
              >
                {testResult.ok ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                ) : (
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                )}
                <div className="min-w-0">
                  <span className="font-medium">{testResult.message}</span>
                  {typeof testResult.latency_ms === 'number' && (
                    <span className="ml-2 font-mono text-[11px] tabular-nums opacity-75">
                      {testResult.latency_ms}ms
                    </span>
                  )}
                  {testResult.detail && (
                    <div className="mt-0.5 break-all font-mono text-[11px] opacity-85">
                      {testResult.detail}
                    </div>
                  )}
                </div>
              </div>
            )}

            {saveSuccess && (
              <div className="flex items-center gap-2 rounded-lg bg-[#ECFDF5] px-3 py-2 text-[12px] text-[#065F46]">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                {saveSuccess}
              </div>
            )}

            {saveError && (
              <div className="flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-[12px] text-red-700">
                <AlertCircle className="h-4 w-4 shrink-0" />
                {saveError}
              </div>
            )}
          </div>

          {/* Clean Modal Footer */}
          <div className="flex items-center justify-between gap-2 border-t border-black/[0.08] bg-[#FAFAFB] px-5 py-3">
            <button
              type="button"
              disabled={testing}
              onClick={handleTest}
              className="press-tactile inline-flex items-center gap-1.5 rounded-lg border border-black/[0.1] bg-white px-3 py-1.5 text-[12px] font-medium text-[#0F1115] hover:bg-[#F3F4F6] disabled:opacity-50"
            >
              {testing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <PlugZap className="h-3.5 w-3.5 text-[#525866]" />
              )}
              测试连接
            </button>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg px-3 py-1.5 text-[12px] font-medium text-[#525866] hover:bg-black/[0.05] hover:text-[#0F1115]"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={saving}
                className="press-tactile inline-flex items-center gap-1.5 rounded-lg bg-[#0F1115] px-4 py-1.5 text-[12px] font-medium text-white hover:bg-[#23262E] disabled:opacity-50"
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
        </form>
      </div>
    </div>
  );
};
