import React from "react";
import { act, createEvent, fireEvent, render, screen, waitFor } from "@testing-library/react";
import SettingsPage from "./SettingsPage";
import { getHealth, getModelClasses, getRuntimeStatus, getSettings, updateSettings } from "../api/cameraApi";
import type { HealthResponse } from "../api/types";

jest.mock("../api/cameraApi", () => ({
  getHealth: jest.fn(), getModelClasses: jest.fn(), getRuntimeStatus: jest.fn(),
  getSettings: jest.fn(), startInference: jest.fn(), stopInference: jest.fn(),
  updateSettings: jest.fn(),
}));

const health = (status: "stopped" | "inferencing"): HealthResponse => ({
  service_status: "ok", status: "online", cameras: [],
  stream: { preview_url: "/api/stream/preview", status: "playing" },
  inference: { status, model_version: "fake-demo-1", fps: 2 },
});

beforeEach(() => {
  jest.resetAllMocks();
  jest.mocked(getModelClasses).mockResolvedValue({
    model_version: "fake-demo-1", available: true, simulated: true, classes: ["cup"],
  });
  jest.mocked(getHealth).mockResolvedValue(health("stopped"));
  jest.mocked(getRuntimeStatus).mockResolvedValue({ inference_state: "idle" });
});
afterEach(() => { jest.useRealTimers(); });

test("uses model classes and follows backend changes without losing unsaved settings", async () => {
  jest.mocked(getSettings).mockResolvedValue({
    inference_fps: 2, confidence_threshold: 0.25, selected_classes: [],
    dedup_seconds: 30, input_size: 640,
  });
  jest.mocked(getModelClasses).mockResolvedValue({
    model_version: "fake-demo-1", available: true, simulated: true, classes: ["cup"],
  });
  jest.mocked(getHealth).mockResolvedValue(health("stopped"));
  jest.mocked(getRuntimeStatus).mockResolvedValue({ inference_state: "idle" });
  jest.useFakeTimers();
  render(<SettingsPage />);
  await act(async () => {});
  expect(screen.getByText("cup")).toBeInTheDocument();
  expect(screen.getByText(/fake-demo-1（模拟）/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("推理频率（帧/秒）"), { target: { value: "3" } });
  jest.mocked(getHealth).mockResolvedValue(health("inferencing"));
  jest.mocked(getRuntimeStatus).mockResolvedValue({ inference_state: "running" });
  await act(async () => { jest.advanceTimersByTime(5000); });
  expect(screen.getByRole("button", { name: "停止识别" })).toBeInTheDocument();
  expect(screen.getByLabelText("推理频率（帧/秒）")).toHaveValue(3);
  jest.useRealTimers();
});

test("failed initial loading cannot save defaults and retry loads the saved settings", async () => {
  jest.mocked(getSettings).mockRejectedValueOnce(new Error("连接失败")).mockResolvedValue({
    inference_fps: 4, confidence_threshold: 0.6, selected_classes: ["cup"],
    dedup_seconds: 20, input_size: 640,
  });
  render(<SettingsPage />);
  expect(await screen.findByRole("alert")).toHaveTextContent("无法读取已保存的设置");
  expect(screen.queryByRole("button", { name: "保存设置" })).not.toBeInTheDocument();
  expect(screen.queryByLabelText("推理频率（帧/秒）")).not.toBeInTheDocument();
  expect(updateSettings).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "重新加载设置" }));
  await waitFor(() => expect(screen.getByLabelText("推理频率（帧/秒）")).toHaveValue(4));
  expect(screen.getByRole("checkbox", { name: "cup" })).toBeChecked();
  expect(updateSettings).not.toHaveBeenCalled();
});

test("status failure prevents saving and recovery preserves unsaved values", async () => {
  jest.mocked(getSettings).mockResolvedValue({
    inference_fps: 2, confidence_threshold: 0.25, selected_classes: [],
    dedup_seconds: 30, input_size: 640,
  });
  jest.mocked(getHealth).mockResolvedValue(health("stopped"));
  jest.useFakeTimers();
  render(<SettingsPage />);
  await act(async () => {});
  fireEvent.change(screen.getByLabelText("推理频率（帧/秒）"), { target: { value: "5" } });
  jest.mocked(getHealth).mockRejectedValue(new Error("离线"));
  await act(async () => { jest.advanceTimersByTime(5000); });
  expect(screen.getByRole("button", { name: "保存设置" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "启动识别" })).toBeDisabled();
  jest.mocked(getHealth).mockResolvedValue(health("stopped"));
  await act(async () => { jest.advanceTimersByTime(5000); });
  expect(screen.getByRole("button", { name: "保存设置" })).toBeEnabled();
  expect(screen.getByLabelText("推理频率（帧/秒）")).toHaveValue(5);
});

test("unsupported saved classes cannot be silently saved as all classes", async () => {
  jest.mocked(getSettings).mockResolvedValue({
    inference_fps: 2, confidence_threshold: 0.25, selected_classes: ["unknown-item"],
    dedup_seconds: 30, input_size: 640,
  });
  render(<SettingsPage />);
  expect(await screen.findByRole("alert")).toHaveTextContent("unknown-item");
  expect(screen.queryByRole("checkbox", {name: "unknown-item"})).not.toBeInTheDocument();
  expect(screen.queryByRole("button", {name: "添加类别"})).not.toBeInTheDocument();
  expect(screen.getByRole("button", {name: "保存设置"})).toBeDisabled();
  expect(updateSettings).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", {name: "移除不支持的类别"}));
  expect(screen.getByRole("checkbox", {name: "全部类别"})).toBeChecked();
  expect(screen.getByRole("button", {name: "保存设置"})).toBeEnabled();
  expect(updateSettings).not.toHaveBeenCalled();
});

test("filter only changes visible supported classes, never the selection", async () => {
  jest.mocked(getSettings).mockResolvedValue({
    inference_fps: 2, confidence_threshold: 0.25, selected_classes: ["cup"],
    dedup_seconds: 30, input_size: 640,
  });
  jest.mocked(getModelClasses).mockResolvedValue({model_version: "demo", available: true, simulated: true, classes: ["cup", "book"]});
  render(<SettingsPage />);
  const search = await screen.findByRole("searchbox", {name: "筛选支持类别"});
  fireEvent.change(search, {target: {value: "BOOK"}});
  const enter = createEvent.keyDown(search, {key: "Enter", cancelable: true});
  fireEvent(search, enter);
  expect(enter.defaultPrevented).toBe(true);
  expect(screen.queryByRole("checkbox", {name: "cup"})).not.toBeInTheDocument();
  expect(screen.getByRole("checkbox", {name: "book"})).not.toBeChecked();
  fireEvent.change(search, {target: {value: ""}});
  expect(screen.getByRole("checkbox", {name: "cup"})).toBeChecked();
  expect(updateSettings).not.toHaveBeenCalled();
});
