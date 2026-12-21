import React, { FormEvent, useEffect, useState } from "react";
import {
  getHealth,
  getModelClasses,
  getRuntimeStatus,
  getSettings,
  startInference,
  stopInference,
  updateSettings,
} from "../api/cameraApi";
import DesktopOperations from "./DesktopOperations";
import type { InferenceStatus, Settings } from "../api/types";

const INITIAL_SETTINGS: Settings = {
  inference_fps: 2,
  confidence_threshold: 0.25,
  selected_classes: [],
  dedup_seconds: 30,
  input_size: 640,
};

function SettingsPage() {
  const [settings, setSettings] = useState<Settings>(INITIAL_SETTINGS);
  const [modelClasses, setModelClasses] = useState<string[]>([]);
  const [classQuery, setClassQuery] = useState("");
  const [modelVersion, setModelVersion] = useState("");
  const [modelAvailable, setModelAvailable] = useState(false);
  const [modelSimulated, setModelSimulated] = useState(false);
  const [inferenceStatus, setInferenceStatus] = useState<InferenceStatus>("idle");
  const [loading, setLoading] = useState(true);
  const [loaded, setLoaded] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [saving, setSaving] = useState(false);
  const [controlPending, setControlPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const unsupportedClasses = modelAvailable ? settings.selected_classes.filter((name) => !modelClasses.includes(name)) : [];

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoaded(false);
    setError(null);
    setStatusError(null);
    Promise.all([getSettings(), getModelClasses(), getHealth(), getRuntimeStatus()])
      .then(([currentSettings, modelInfo, health, runtimeStatus]) => {
        if (!active) return;
        setSettings(currentSettings);
        setModelClasses(modelInfo.classes);
        setModelVersion(modelInfo.model_version);
        setModelAvailable(modelInfo.available);
        setModelSimulated(modelInfo.simulated);
        const inferenceActive = ["running", "starting", "waiting_for_frame", "stopping"]
          .includes(runtimeStatus.inference_state);
        setInferenceStatus(inferenceActive ? "inferencing" : health.inference.status);
        setLoaded(true);
      })
      .catch((e: unknown) => {
        if (active) setError(e instanceof Error ? e.message : "加载设置失败");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loadAttempt]);

  useEffect(() => {
    if (loading || !loaded || controlPending) return;
    let active = true;
    let pending = false;
    const refreshStatus = async () => {
      if (pending) return;
      pending = true;
      try {
        const [health, runtime] = await Promise.all([getHealth(), getRuntimeStatus()]);
        if (!active) return;
        const running = ["running", "starting", "waiting_for_frame", "stopping"]
          .includes(runtime.inference_state);
        setInferenceStatus(running ? "inferencing" : health.inference.status);
        setStatusError(null);
      } catch {
        if (active) setStatusError("无法读取后台状态，正在重试。");
      } finally {
        pending = false;
      }
    };
    const timer = window.setInterval(() => void refreshStatus(), 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [loading, loaded, controlPending]);

  const updateNumber = (key: "inference_fps" | "confidence_threshold" | "dedup_seconds" | "input_size", value: string) => {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) {
      setSettings((current) => ({ ...current, [key]: parsed }));
      setNotice(null);
    }
  };

  const toggleCategory = (category: string) => {
    setSettings((current) => {
      const selected = new Set(current.selected_classes);
      if (selected.has(category)) selected.delete(category);
      else selected.add(category);
      return { ...current, selected_classes: Array.from(selected) };
    });
    setNotice(null);
  };

  const saveSettings = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving || !loaded || statusError || !modelAvailable || unsupportedClasses.length > 0) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await updateSettings({
        inference_fps: settings.inference_fps,
        confidence_threshold: settings.confidence_threshold,
        selected_classes: settings.selected_classes,
        dedup_seconds: settings.dedup_seconds,
        input_size: settings.input_size,
      });
      setSettings(saved);
      setNotice("设置已保存并由后端确认。");
    } catch (e) {
      setError(e instanceof Error ? e.message : "保存设置失败");
    } finally {
      setSaving(false);
    }
  };

  const toggleInference = async () => {
    if (controlPending || !loaded || statusError) return;
    setControlPending(true);
    setError(null);
    setNotice(null);
    try {
      if (inferenceStatus === "inferencing") {
        await stopInference();
        setInferenceStatus("stopped");
      } else {
        await startInference();
        setInferenceStatus("inferencing");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "识别控制失败");
    } finally {
      setControlPending(false);
    }
  };

  if (loading) {
    return (
      <div className="settings-page" aria-live="polite">
        <div className="preview-loading-spinner" />
        <span>正在读取后端设置…</span>
      </div>
    );
  }

  if (!loaded) {
    return (
      <div className="settings-page">
        <section className="settings-card">
          <h2 className="panel-title">识别设置</h2>
          <p className="events-error" role="alert">无法读取已保存的设置：{error}</p>
          <p className="settings-hint">尚未加载真实设置，已禁止编辑和保存，避免覆盖原配置。请启动后台后重新加载。</p>
          <button type="button" className="control-btn" onClick={() => setLoadAttempt((value) => value + 1)}>
            重新加载设置
          </button>
        </section>
        <DesktopOperations />
      </div>
    );
  }

  return (
    <div className="settings-page">
      <section className="settings-card">
        <header className="settings-header">
          <div>
            <h2 className="panel-title">识别设置</h2>
            <p className="panel-desc">识别参数通过后端保存；桌面版可在下方配置摄像头连接地址。</p>
          </div>
          <span className={`status-badge status-badge-${inferenceStatus}`}>
            <span className={`status-dot status-dot-${inferenceStatus}`} />
            {inferenceStatus === "inferencing" ? "识别中" : inferenceStatus === "error" ? "异常" : "未识别"}
          </span>
        </header>

        <form onSubmit={saveSettings}>
          <div className="settings-grid">
            <div className="form-group">
              <label htmlFor="confidence-threshold">
                置信度阈值 <span>{Math.round(settings.confidence_threshold * 100)}%</span>
              </label>
              <input
                id="confidence-threshold"
                type="range"
                min="0"
                max="1"
                step="0.01"
                value={settings.confidence_threshold}
                onChange={(event) => updateNumber("confidence_threshold", event.target.value)}
              />
            </div>
            <div className="form-group">
              <label htmlFor="inference-fps">推理频率（帧/秒）</label>
              <input
                id="inference-fps"
                className="settings-input"
                type="number"
                min="0.1"
                max="30"
                step="0.1"
                value={settings.inference_fps}
                onChange={(event) => updateNumber("inference_fps", event.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="dedup-seconds">事件合并间隔（秒）</label>
              <input
                id="dedup-seconds"
                className="settings-input"
                type="number"
                min="0"
                max="3600"
                step="1"
                value={settings.dedup_seconds}
                onChange={(event) => updateNumber("dedup_seconds", event.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="input-size">模型输入尺寸</label>
              <input
                id="input-size"
                className="settings-input"
                type="number"
                min="32"
                max="2048"
                step="32"
                value={settings.input_size}
                onChange={(event) => updateNumber("input_size", event.target.value)}
                required
              />
              <span className="settings-hint">必须是 32 的倍数（32–2048）。</span>
            </div>
          </div>

          <fieldset className="category-fieldset" disabled={!modelAvailable}>
            <legend>检测类别</legend>
            <p className="settings-hint">
              {modelAvailable
                ? `当前模型：${modelVersion || "未知"}${modelSimulated ? "（模拟）" : ""}`
                : `当前模型不可用，无法读取支持类别${modelVersion ? `（${modelVersion}）` : ""}`}
            </p>
            <p className="settings-hint">这里只筛选当前模型支持的类别，不会训练模型或新增识别能力。未选择具体类别时表示全部支持类别。</p>
            {unsupportedClasses.length > 0 && (
              <div className="events-error" role="alert">
                旧设置包含不支持的类别：{unsupportedClasses.join("、")}。处理后才能保存；不会自动修改后台配置。
                <button type="button" className="control-btn" onClick={() => {
                  setSettings((current) => ({...current, selected_classes: current.selected_classes.filter((name) => modelClasses.includes(name))}));
                  setNotice("已从待保存设置移除不支持的类别。请检查选择后保存；未选择具体类别表示全部。");
                }}>移除不支持的类别</button>
              </div>
            )}
            <label className="category-option">
              <input
                type="checkbox"
                checked={settings.selected_classes.length === 0}
                onChange={() => {
                  setSettings((current) => ({ ...current, selected_classes: [] }));
                  setNotice(null);
                }}
              />
              全部类别
            </label>
            {modelClasses.length > 0 && (
              <>
              <label className="form-group">筛选支持类别
                <input type="search" className="settings-input" value={classQuery} onChange={(event) => setClassQuery(event.target.value)} onKeyDown={(event) => {if (event.key === "Enter") event.preventDefault();}} placeholder="按类别名称筛选，不新增类别" />
              </label>
              <div className="category-options">
                {modelClasses.filter((category) => category.toLowerCase().includes(classQuery.trim().toLowerCase())).map((category) => (
                  <label className="category-option" key={category} title={category}>
                    <input
                      type="checkbox"
                      checked={settings.selected_classes.includes(category)}
                      onChange={() => toggleCategory(category)}
                    />
                    <span>{category}</span>
                  </label>
                ))}
              </div>
              </>
            )}
            {modelClasses.length === 0 && (
              <p className="settings-hint">
                {modelAvailable ? "当前模型未提供支持类别。" : "模型不可用，暂时没有可选类别。"}
              </p>
            )}
          </fieldset>

          <div className="settings-readonly">
            <div className="info-row">
              <span className="info-label">模型</span>
              <span className="info-value">{settings.model || "由后端启动配置决定"}</span>
            </div>
            <div className="info-row">
              <span className="info-label">摄像头</span>
              <span className="info-value">{settings.camera_id || "由后端启动配置决定"}</span>
            </div>
          </div>

          {error && <div className="events-error" role="alert">{error}</div>}
          {statusError && <div className="events-error" role="alert">{statusError}</div>}
          {notice && <p className="settings-notice" role="status">{notice}</p>}
          <div className="settings-actions">
            <button type="submit" className="primary-btn" disabled={saving || !!statusError || !modelAvailable || unsupportedClasses.length > 0}>
              {saving ? "保存中…" : "保存设置"}
            </button>
            <button
              type="button"
              className={inferenceStatus === "inferencing" ? "control-btn control-btn-stop" : "control-btn control-btn-start"}
              onClick={() => void toggleInference()}
              disabled={controlPending || !!statusError}
            >
              {controlPending ? "处理中…" : inferenceStatus === "inferencing" ? "停止识别" : "启动识别"}
            </button>
          </div>
        </form>
      </section>
      <DesktopOperations />
    </div>
  );
}

export default SettingsPage;
