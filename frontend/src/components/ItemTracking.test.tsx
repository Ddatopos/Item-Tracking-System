import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import ItemTracking from "./ItemTracking";
import { getItemCategories, getItemLastAppearance } from "../api/itemApi";

jest.mock("../api/itemApi", () => ({
  getItemCategories: jest.fn(), getItemLastAppearance: jest.fn(),
  getImageUrl: (path: string) => path,
}));

beforeEach(() => jest.resetAllMocks());

test("retry reloads a failed category list before querying", async () => {
  jest.mocked(getItemCategories).mockRejectedValueOnce(new Error("离线")).mockResolvedValue(["cup"]);
  jest.mocked(getItemLastAppearance).mockResolvedValue({
    category: "cup", image_path: "/cup.jpg", timestamp: "2026-12-16T14:54:15.857+00:00",
  });
  render(<ItemTracking />);
  expect(await screen.findByText(/加载物品列表失败/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "重试查询" }));
  await waitFor(() => expect(screen.getByRole("combobox")).toHaveValue("cup"));
  expect(getItemCategories).toHaveBeenCalledTimes(2);
  expect(getItemLastAppearance).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "查询该类别最后出现记录" }));
  expect(await screen.findByAltText("cup 最后出现")).toBeInTheDocument();
  expect(screen.getByText("2026-12-16 22:54:15（北京时间）")).toBeInTheDocument();
});

test("refresh finds categories recorded after an initially empty list", async () => {
  jest.mocked(getItemCategories).mockResolvedValueOnce([]).mockResolvedValue(["book"]);
  render(<ItemTracking />);
  expect(await screen.findByText(/暂无检测记录/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "刷新物品类别" }));
  await waitFor(() => expect(screen.getByRole("combobox")).toHaveValue("book"));
});
