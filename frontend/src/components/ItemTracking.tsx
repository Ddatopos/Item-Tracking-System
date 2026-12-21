import React, { useCallback, useEffect, useState } from "react";
import {
  getImageUrl,
  getItemCategories,
  getItemLastAppearance,
  ItemLastAppearance,
} from "../api/itemApi";
import "../App.css";
import { formatBeijingTime } from "../utils/dateTime";

function ItemTracking() {
  const [categories, setCategories] = useState<string[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<string>("");
  const [result, setResult] = useState<ItemLastAppearance | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [categoriesLoading, setCategoriesLoading] = useState<boolean>(true);
  const [categoriesError, setCategoriesError] = useState(false);
  const [imageLoading, setImageLoading] = useState<boolean>(false);
  const [imageZoom, setImageZoom] = useState<number>(1);

  const MIN_ZOOM = 0.5;
  const MAX_ZOOM = 2;
  const ZOOM_STEP = 0.25;

  useEffect(() => {
    setImageZoom(1);
  }, [result?.image_path]);

  const loadCategories = useCallback(async () => {
    setCategoriesLoading(true);
    setError(null);
    try {
      const result = await getItemCategories();
      const list = Array.isArray(result) ? result : [];
      setCategories(list);
      setSelectedCategory((previous) => list.includes(previous) ? previous : list[0] || "");
      setCategoriesError(false);
    } catch (e) {
      setCategoriesError(true);
      setError("加载物品列表失败：" + (e instanceof Error ? e.message : "网络错误"));
    } finally {
      setCategoriesLoading(false);
    }
  }, []);

  useEffect(() => { void loadCategories(); }, [loadCategories]);

  const handleSearch = (isRetry = false) => {
    if (!selectedCategory?.trim()) return;
    setError(null);
    setResult(null);
    setLoading(true);
    getItemLastAppearance(selectedCategory.trim(), { cacheBust: isRetry })
      .then((data) => {
        if (!data || !data.image_path) {
          setError(isRetry ? "仍无法加载，请检查网络后重试" : "未返回有效结果，请重试");
          return;
        }
        setResult({
          category: data.category ?? selectedCategory,
          image_path: data.image_path,
          processed_image_path: data.processed_image_path ?? null,
          timestamp: data.timestamp ?? "",
        });
        setImageLoading(true);
      })
      .catch((e: Error) => {
        setError(isRetry ? "仍无法加载，请检查网络后重试" : e.message || "查询失败");
      })
      .finally(() => setLoading(false));
  };

  const displayPath = result?.processed_image_path || result?.image_path;
  const imageUrl = displayPath ? getImageUrl(displayPath) : "";

  const handleRetry = () => {
    if (categoriesError) void loadCategories();
    else {
      setError(null);
      handleSearch(true);
    }
  };

  const zoomIn = () => {
    setImageZoom((z) => Math.min(MAX_ZOOM, z + ZOOM_STEP));
  };
  const zoomOut = () => {
    setImageZoom((z) => Math.max(MIN_ZOOM, z - ZOOM_STEP));
  };
  const zoomReset = () => {
    setImageZoom(1);
  };

  return (
    <div className="history-layout">
      <section className="search-panel" aria-label="物品查询">
        <h2 className="panel-title">类别最后出现查询</h2>
        <p className="panel-desc">查询该类别最近被检测到的时间与图像；不能区分同类中的指定物品，也不预测消失位置。</p>

        <div className="form-group">
          <label htmlFor="item-select">物品类别</label>
          <select
            id="item-select"
            className="select"
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            disabled={categoriesLoading}
            aria-busy={categoriesLoading}
            aria-label="选择要查询的物品类别"
          >
            <option value="">请选择物品类别</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
          <button type="button" className="control-btn" onClick={() => void loadCategories()} disabled={categoriesLoading || loading}>
            {categoriesLoading ? "加载类别中…" : "刷新物品类别"}
          </button>
          {!categoriesLoading && !categoriesError && categories.length === 0 && (
            <p className="settings-hint">暂无检测记录，识别产生记录后请刷新物品类别。</p>
          )}
        </div>

        <button
          type="button"
          className="primary-btn"
          onClick={() => handleSearch()}
          disabled={!selectedCategory?.trim() || loading}
          aria-busy={loading}
          aria-label={loading ? "查询中" : "查询该类别最后出现记录"}
        >
          {loading && <span className="btn-spinner" aria-hidden />}
          <span className="btn-text">{loading ? "查询中…" : "查询该类别最后出现记录"}</span>
        </button>
      </section>

      <section className="result-panel" aria-label="查询结果" aria-live="polite" aria-atomic="true">
        <h2 className="panel-title">{result ? `${result.category} · 最后出现` : "查询结果预览"}</h2>
        <div className="result-card">
          <div
            className={`image-container image-container-1920x1080 ${
              imageUrl && !imageLoading ? "image-container-zoomable" : ""
            }`}
          >
            {imageUrl ? (
              <>
                <div className="image-container-scroll">
                  {imageLoading && (
                    <div className="image-loading" aria-hidden>
                      <span className="image-loading-spinner" />
                      <span>加载图片中…</span>
                    </div>
                  )}
                  <div
                    className="image-zoom-wrapper"
                    style={{
                      width: `${100 * imageZoom}%`,
                      height: `${100 * imageZoom}%`,
                    }}
                  >
                    <img
                      src={imageUrl}
                      alt={`${result?.category ?? "物品"} 最后出现`}
                      className="result-image"
                      onLoad={() => setImageLoading(false)}
                      onError={() => setImageLoading(false)}
                      style={{ opacity: imageLoading ? 0 : 1 }}
                      draggable={false}
                    />
                  </div>
                </div>
                {!imageLoading && (
                  <div className="image-zoom-controls" aria-label="图片缩放">
                    <button
                      type="button"
                      className="image-zoom-btn"
                      onClick={zoomOut}
                      disabled={imageZoom <= MIN_ZOOM}
                      title="缩小"
                      aria-label="缩小"
                    >
                      −
                    </button>
                    <button
                      type="button"
                      className="image-zoom-btn image-zoom-btn-value"
                      onClick={zoomReset}
                      title="还原 100%"
                      aria-label={`当前 ${Math.round(imageZoom * 100)}%，点击还原`}
                    >
                      {Math.round(imageZoom * 100)}%
                    </button>
                    <button
                      type="button"
                      className="image-zoom-btn"
                      onClick={zoomIn}
                      disabled={imageZoom >= MAX_ZOOM}
                      title="放大"
                      aria-label="放大"
                    >
                      +
                    </button>
                  </div>
                )}
              </>
            ) : (
              <div className="image-placeholder">
                <span className="placeholder-icon" aria-hidden>
                  📷
                </span>
                <span>{loading ? "正在查询…" : "选择类别并点击「查询该类别最后出现记录」"}</span>
              </div>
            )}
          </div>
          <div className="result-info">
            <div className="info-row">
              <span className="info-label">物品类别</span>
              <span className="info-value">{result?.category ?? "—"}</span>
            </div>
            <div className="info-row">
              <span className="info-label">最后出现时间</span>
              <span className="info-value">{formatBeijingTime(result?.timestamp)}</span>
            </div>
          </div>
        </div>
        {error && (
          <div className="error-box">
            <p className="error-msg">{error}</p>
            <button
              type="button"
              className="retry-btn"
              onClick={handleRetry}
              disabled={categoriesLoading || loading}
              aria-label="重试查询"
            >
              重试
            </button>
          </div>
        )}
      </section>
    </div>
  );
}

export default ItemTracking;
