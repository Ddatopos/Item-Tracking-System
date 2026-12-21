import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import EventHistory from "./EventHistory";
import { getCameras, getEvents } from "../api/cameraApi";
import { getItemCategories } from "../api/itemApi";

jest.mock("../api/cameraApi", () => ({getEvents: jest.fn(), getCameras: jest.fn(), exportEvents: jest.fn()}));
jest.mock("../api/itemApi", () => ({getItemCategories: jest.fn(), getImageUrl: (path: string) => path}));

beforeEach(() => jest.resetAllMocks());

test("history refresh retries records and reloads filter options after failure", async () => {
  jest.mocked(getEvents).mockRejectedValueOnce(new Error("连接失败")).mockResolvedValue({
    events: [], total: 0, limit: 20, offset: 0,
  });
  jest.mocked(getCameras).mockResolvedValue({cameras: [], active_camera_id: "", state: "idle"});
  jest.mocked(getItemCategories).mockResolvedValueOnce([]).mockResolvedValue(["cup"]);
  render(<EventHistory />);
  expect(await screen.findByText(/历史记录加载失败/)).toBeInTheDocument();
  expect(screen.queryByText("没有符合条件的检测事件")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", {name: "刷新历史"}));
  expect(await screen.findByText("没有符合条件的检测事件")).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("option", {name: "cup"})).toBeInTheDocument());
  expect(getEvents).toHaveBeenCalledTimes(2);
  expect(getCameras).toHaveBeenCalledTimes(2);
});

test("history formats UTC records and submits Beijing date filters as UTC instants", async () => {
  jest.mocked(getEvents).mockResolvedValue({events: [{
    event_id: "tz-event", frame_id: "1", camera_id: "camera-1", room: "宿舍",
    class_name: "bottle", confidence: .9, bbox: [1, 2, 30, 40],
    captured_at: "2026-12-16T14:54:15.857+00:00", model_version: "test-model",
    raw_image_path: "images/test.jpg", annotated_image_path: "processed_images/test.jpg",
  }], total: 1, limit: 20, offset: 0});
  jest.mocked(getCameras).mockResolvedValue({cameras: [], active_camera_id: "", state: "idle"});
  jest.mocked(getItemCategories).mockResolvedValue(["bottle"]);
  render(<EventHistory />);
  expect(await screen.findByText("2026-12-16 22:54:15（北京时间）")).toBeInTheDocument();
  expect(screen.getByText(/CSV 保留原始带时区时间/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/开始时间/), {target: {value: "2026-12-16T22:00"}});
  fireEvent.change(screen.getByLabelText(/结束时间/), {target: {value: "2026-12-16T23:00"}});
  await waitFor(() => expect(getEvents).toHaveBeenLastCalledWith(expect.objectContaining({
    since: "2026-12-16T14:00:00.000Z", until: "2026-12-16T15:00:00.000Z",
  })));
});
