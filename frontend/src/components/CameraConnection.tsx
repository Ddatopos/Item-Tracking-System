import React, { FormEvent, useEffect, useState } from "react";
import { getDesktopApi } from "../api/desktopApi";
import type { DesktopOperationResult } from "../api/types";

function CameraConnection() {
  const [available, setAvailable] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [pending, setPending] = useState(false);
  const [source, setSource] = useState("");
  const [activeSource, setActiveSource] = useState<string | null>(null);
  const [overridden, setOverridden] = useState(false);
  const [restartRequired, setRestartRequired] = useState(false);
  const [feedback, setFeedback] = useState<DesktopOperationResult | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    const readConfiguration = async () => {
      const api = getDesktopApi();
      if (!api || typeof api.get_camera_config !== "function") return;
      setAvailable(true);
      setPending(true);
      setLoaded(false);
      try {
        const reply = await api.get_camera_config();
        if (!active) return;
        if (reply.ok && reply.data && typeof reply.data.camera_source === "string") {
          setSource(reply.data.camera_kind === "mock" ? "" : reply.data.camera_source);
          setActiveSource(typeof reply.data.active_source === "string" ? reply.data.active_source : null);
          setOverridden(reply.data.environment_override === true);
          setRestartRequired(reply.data.restart_required === true);
          setFeedback(null);
          setLoaded(true);
        } else setFeedback({ok: false, message: reply.message || "无法读取摄像头配置"});
      } catch (error) {
        if (active) setFeedback({ok: false, message: error instanceof Error ? error.message : "无法读取摄像头配置"});
      } finally {
        if (active) setPending(false);
      }
    };
    void readConfiguration();
    window.addEventListener("pywebviewready", readConfiguration);
    return () => {active = false; window.removeEventListener("pywebviewready", readConfiguration);};
  }, [reload]);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    const api = getDesktopApi();
    if (!api || pending || !loaded || overridden) return;
    setPending(true);
    try {
      const reply = await api.set_camera_source(source.trim());
      setFeedback(reply);
      if (reply.ok) setRestartRequired(true);
    } catch (error) {
      setFeedback({ok: false, message: error instanceof Error ? error.message : "保存失败"});
    } finally {setPending(false);}
  };

  if (!available) return null;
  return (
    <section className="settings-card" aria-labelledby="camera-connection-title">
      <h2 className="panel-title" id="camera-connection-title">摄像头连接</h2>
      <p className="panel-desc">仅保存连接地址，不会自动切换画面。保存后请停止后台再启动，或重新打开软件。</p>
      <form onSubmit={save}>
        <div className="form-group">
          <label htmlFor="camera-video-address">摄像头视频地址</label>
          <input id="camera-video-address" className="settings-input" type="url" required maxLength={2048}
            value={source} onChange={(event) => setSource(event.target.value)}
            disabled={pending || !loaded || overridden} placeholder="http://树莓派IP:8080/video" />
          <span className="settings-hint">支持 HTTP、HTTPS、RTSP 视频流；不要填 /health 或 /snapshot。保存成功不表示设备已连接。</span>
        </div>
        {activeSource && <p className="settings-hint">本次后台使用：{activeSource}</p>}
        {overridden && <p className="events-error">当前摄像头由启动环境变量指定，界面不能覆盖。</p>}
        {restartRequired && <p className="settings-hint">存在待生效配置；导出日志引起的临时重启不会应用新地址。</p>}
        {feedback && <p className={feedback.ok ? "settings-notice" : "events-error"} role={feedback.ok ? "status" : "alert"}>{feedback.message}</p>}
        <div className="settings-actions">
          <button type="submit" className="primary-btn" disabled={pending || !loaded || overridden}>保存视频地址</button>
          <button type="button" className="control-btn" disabled={pending} onClick={() => setReload((value) => value + 1)}>重新读取连接配置</button>
        </div>
      </form>
    </section>
  );
}

export default CameraConnection;
