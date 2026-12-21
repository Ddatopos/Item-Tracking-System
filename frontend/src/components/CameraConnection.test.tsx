import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import CameraConnection from "./CameraConnection";
import { getDesktopApi } from "../api/desktopApi";

jest.mock("../api/desktopApi", () => ({getDesktopApi: jest.fn()}));

function cameraApi(overrides = {}) {
  return {
    get_camera_config: jest.fn().mockResolvedValue({ok: true, message: "ok", data: {
      camera_kind: "opencv", camera_source: "http://old.test/video", active_source: "http://old.test/video",
    }}),
    set_camera_source: jest.fn().mockResolvedValue({ok: true, message: "视频地址已保存，重启后台后生效。"}),
    start: jest.fn(), stop: jest.fn(),
    ...overrides,
  };
}

afterEach(() => jest.resetAllMocks());

test("camera configuration is saved through the bridge without restarting or connecting", async () => {
  const api = cameraApi();
  jest.mocked(getDesktopApi).mockReturnValue(api as any);
  render(<CameraConnection />);
  const input = await screen.findByLabelText("摄像头视频地址");
  await waitFor(() => expect(input).toHaveValue("http://old.test/video"));
  fireEvent.change(input, {target: {value: "http://new.test:8080/video"}});
  fireEvent.click(screen.getByRole("button", {name: "保存视频地址"}));
  expect(await screen.findByRole("status")).toHaveTextContent("已保存");
  expect(api.set_camera_source).toHaveBeenCalledWith("http://new.test:8080/video");
  expect(api.start).not.toHaveBeenCalled();
  expect(api.stop).not.toHaveBeenCalled();
});

test("failed reads disable saving and can be retried", async () => {
  const api = cameraApi();
  api.get_camera_config.mockRejectedValueOnce(new Error("配置读取失败"));
  jest.mocked(getDesktopApi).mockReturnValue(api as any);
  render(<CameraConnection />);
  expect(await screen.findByRole("alert")).toHaveTextContent("配置读取失败");
  expect(screen.getByRole("button", {name: "保存视频地址"})).toBeDisabled();
  fireEvent.click(screen.getByRole("button", {name: "重新读取连接配置"}));
  await waitFor(() => expect(screen.getByRole("button", {name: "保存视频地址"})).toBeEnabled());
  expect(api.set_camera_source).not.toHaveBeenCalled();
});

test("environment overrides are visible and cannot be overwritten", async () => {
  const api = cameraApi();
  api.get_camera_config.mockResolvedValue({ok: true, message: "ok", data: {
    camera_kind: "opencv", camera_source: "http://old.test/video", active_source: "http://old.test/video", environment_override: true,
  }} as any);
  jest.mocked(getDesktopApi).mockReturnValue(api as any);
  render(<CameraConnection />);
  expect(await screen.findByText(/界面不能覆盖/)).toBeInTheDocument();
  expect(screen.getByRole("button", {name: "保存视频地址"})).toBeDisabled();
});
