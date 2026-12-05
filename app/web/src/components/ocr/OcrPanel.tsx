import { GlobalWorkerOptions, getDocument, type PDFDocumentProxy } from "pdfjs-dist";
import workerSrc from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { ChevronLeft, ChevronRight, Files, ListTree } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import type { OcrPayload } from "../../api/types";
import { documentsApi } from "../../api/documents";
import { Badge, Card } from "../ui/primitives";

GlobalWorkerOptions.workerSrc = workerSrc;

type LayoutBlock = NonNullable<OcrPayload["layout"]>[number];

function splitMarkdownPages(markdown: string): Record<number, string> {
  const pages: Record<number, string> = {};
  const re = /<!--\s*page\s+(\d+)\s+of\s+\d+\s*-->/gi;
  const matches = [...markdown.matchAll(re)];
  if (matches.length === 0) {
    return { 1: markdown };
  }
  matches.forEach((match, index) => {
    const start = (match.index ?? 0) + match[0].length;
    const end = index + 1 < matches.length ? matches[index + 1].index ?? markdown.length : markdown.length;
    pages[Number(match[1])] = markdown.slice(start, end).trim();
  });
  return pages;
}

export function OcrPanel({
  payload,
  documentId,
  filename
}: {
  payload: OcrPayload;
  documentId: string;
  filename: string;
}) {
  const layout = useMemo(() => payload.layout ?? [], [payload.layout]);
  const mdPages = useMemo(() => splitMarkdownPages(payload.markdown || ""), [payload.markdown]);
  const [activeId, setActiveId] = useState("");
  const [currentPage, setCurrentPage] = useState(1);
  const [view, setView] = useState<"md" | "coords">("md");

  const activeBlock =
    layout.find((block) => block.block_id === activeId && Number(block.page_no) === currentPage) ??
    null;
  const pageBlocks = useMemo(
    () => layout.filter((block) => Number(block.page_no) === currentPage),
    [layout, currentPage]
  );
  const pageMarkdown =
    mdPages[currentPage] ??
    payload.pages?.find((page) => Number(page.page_no) === currentPage)?.markdown ??
    (currentPage === 1 ? payload.markdown : "");

  const fileUrl = documentsApi.fileUrl(documentId);

  function selectBlock(block: LayoutBlock) {
    setActiveId(block.block_id);
    setCurrentPage(Number(block.page_no) || 1);
    setView("coords");
  }

  function changePage(page: number) {
    setCurrentPage(page);
    setActiveId("");
  }

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1.2fr_0.8fr]">
      <Card className="flex min-w-0 flex-col overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-5 py-3">
          <div>
            <h3 className="text-sm font-semibold">PDF 原文</h3>
            <p className="truncate text-xs text-muted-foreground">{filename}</p>
          </div>
          <div className="flex items-center gap-2">
            <a
              href={fileUrl}
              target="_blank"
              rel="noreferrer"
              className="text-xs font-medium text-primary-strong hover:underline"
            >
              新窗口
            </a>
          </div>
        </div>
        <PdfPage
          fileUrl={fileUrl}
          pageNo={currentPage}
          onPageChange={changePage}
          bbox={activeBlock?.bbox ?? null}
          label={activeBlock?.block_id ?? ""}
        />
      </Card>

      <Card className="flex min-w-0 flex-col overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-5 py-3">
          <div>
            <h3 className="text-sm font-semibold">OCR 结果</h3>
            <p className="text-xs text-muted-foreground">
              第 {currentPage} 页 · {Object.keys(mdPages).length || payload.pages?.length || 0} 页
            </p>
          </div>
          <div className="flex items-center gap-1 rounded-lg border border-border bg-background-soft p-0.5">
            <button
              type="button"
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs ${
                view === "md" ? "bg-card shadow-soft" : "text-muted-foreground"
              }`}
              onClick={() => setView("md")}
            >
              <Files className="h-3.5 w-3.5" />
              MD原文
            </button>
            <button
              type="button"
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs ${
                view === "coords" ? "bg-card shadow-soft" : "text-muted-foreground"
              }`}
              onClick={() => {
                setView("coords");
                if (!activeId && pageBlocks.length) setActiveId(pageBlocks[0].block_id);
              }}
            >
              <ListTree className="h-3.5 w-3.5" />
              坐标块对照
            </button>
          </div>
        </div>

        {view === "md" ? (
          <pre className="h-[calc(100vh-330px)] min-h-[480px] overflow-auto whitespace-pre-wrap px-5 py-4 font-mono text-[12px] leading-relaxed text-foreground">
            {pageMarkdown || "（本页无 OCR 文本）"}
          </pre>
        ) : (
          <div className="grid h-[calc(100vh-330px)] min-h-[480px] grid-cols-[42%_58%] overflow-hidden">
            <div className="overflow-auto border-r border-border bg-muted/10">
              {pageBlocks.length === 0 ? (
                <p className="px-4 py-3 text-xs text-muted-foreground">本页暂无坐标块数据</p>
              ) : (
                pageBlocks.map((block) => (
                  <button
                    key={block.block_id}
                    type="button"
                    onClick={() => selectBlock(block)}
                    className={`block w-full border-b border-border/60 px-4 py-2 text-left text-xs hover:bg-card ${
                      activeId === block.block_id ? "bg-card font-medium" : ""
                    }`}
                  >
                    <span className="block text-[10px] text-muted-foreground">
                      P{block.page_no} · {block.type} · bbox [
                      {block.bbox.map((v) => Number(v).toFixed(3)).join(", ")}]
                    </span>
                  </button>
                ))
              )}
            </div>
            <div className="overflow-auto p-4">
              {activeBlock ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    <Badge tone="neutral">P{activeBlock.page_no}</Badge>
                    <span>{activeBlock.type}</span>
                    <span>
                      bbox [{activeBlock.bbox.map((v) => Number(v).toFixed(3)).join(", ")}]
                    </span>
                  </div>
                  <h4 className="text-sm font-semibold">坐标块原文</h4>
                  <p className="whitespace-pre-wrap break-words rounded-lg border border-border bg-background-soft p-3 text-[12px] leading-relaxed text-foreground">
                    {activeBlock.text || "（无文本）"}
                  </p>
                </div>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-muted-foreground">
                  点击左侧坐标块查看原文
                </div>
              )}
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}

export function PdfPage({
  fileUrl,
  pageNo,
  onPageChange,
  bbox,
  label
}: {
  fileUrl: string;
  pageNo: number;
  onPageChange: (page: number) => void;
  bbox: number[] | null;
  label: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [numPages, setNumPages] = useState(1);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [zoom, setZoom] = useState(1);
  const [error, setError] = useState("");

  useEffect(() => {
    const element = wrapRef.current;
    if (!element) return;
    const update = () =>
      setBox({ width: element.clientWidth, height: element.clientHeight });
    update();
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    let cancelled = false;
    setError("");
    getDocument({ url: fileUrl, wasmUrl: "/pdfjs/wasm/", standardFontDataUrl: "/pdfjs/standard_fonts/", cMapUrl: "/pdfjs/cmaps/", cMapPacked: true })
      .promise.then((doc) => {
        if (cancelled) return;
        setPdf(doc);
        setNumPages(doc.numPages);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message || "PDF 加载失败");
      });
    return () => {
      cancelled = true;
    };
  }, [fileUrl]);

  const current = Math.min(Math.max(1, pageNo), numPages);

  useEffect(() => {
    if (!pdf) return;
    let cancelled = false;
    (async () => {
      const page = await pdf.getPage(current);
      if (cancelled) return;
      const base = page.getViewport({ scale: 1 });
      const availableWidth = Math.max(280, (box.width || 760) - 24);
      const scale = Math.max(0.2, (availableWidth / base.width) * zoom);
      const viewport = page.getViewport({ scale });
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ratio = window.devicePixelRatio || 1;
      canvas.width = Math.floor(viewport.width * ratio);
      canvas.height = Math.floor(viewport.height * ratio);
      canvas.style.width = `${viewport.width}px`;
      canvas.style.height = `${viewport.height}px`;
      const context = canvas.getContext("2d");
      if (!context) return;
      context.clearRect(0, 0, canvas.width, canvas.height);
      await page.render({
        canvas: null,
        canvasContext: context,
        viewport,
        transform: [ratio, 0, 0, ratio, 0, 0]
      } as never).promise;
      if (!cancelled) {
        const rect = canvas.getBoundingClientRect();
        setSize({ width: rect.width, height: rect.height });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [pdf, current, box.width, zoom]);

  useEffect(() => {
    const element = wrapRef.current;
    if (!element || !size.height) return;
    if (!bbox) {
      element.scrollTop = 0;
      element.scrollLeft = 0;
      return;
    }
    const canvasTop = canvasRef.current?.offsetTop ?? 0;
    const blockTop = bbox[1] * size.height;
    element.scrollTop = Math.max(0, canvasTop + blockTop - element.clientHeight * 0.25);
  }, [current, bbox, size.height]);

  const overlay = bbox && size.width > 0 && size.height > 0
    ? {
        left: `${Math.max(0, bbox[0]) * size.width}px`,
        top: `${Math.max(0, bbox[1]) * size.height}px`,
        width: `${Math.max(2, (bbox[2] - bbox[0]) * size.width)}px`,
        height: `${Math.max(2, (bbox[3] - bbox[1]) * size.height)}px`
      }
    : null;

  return (
    <div className="flex min-h-[480px] flex-col bg-muted/20">
      <div className="flex items-center justify-between border-b border-border bg-card px-4 py-2 text-xs text-muted-foreground">
        <button
          type="button"
          className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-border bg-card disabled:opacity-40"
          disabled={current <= 1}
          onClick={() => onPageChange(current - 1)}
          aria-label="上一页"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
        <span>第 {current} / {numPages} 页</span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-border bg-card disabled:opacity-40"
            disabled={zoom <= 1}
            onClick={() => setZoom((value) => Math.max(1, Number((value - 0.15).toFixed(2))))}
            aria-label="缩小 PDF"
          >
            −
          </button>
          <span className="w-12 text-center">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-border bg-card"
            onClick={() => setZoom((value) => Math.min(2.5, Number((value + 0.15).toFixed(2))))}
            aria-label="放大 PDF"
          >
            +
          </button>
          <button
            type="button"
            className="inline-flex h-7 items-center justify-center rounded-md border border-border bg-card px-2"
            onClick={() => setZoom(1)}
          >
            适应
          </button>
        </div>
        <button
          type="button"
          className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-border bg-card disabled:opacity-40"
          disabled={current >= numPages}
          onClick={() => onPageChange(current + 1)}
          aria-label="下一页"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
      <div
        ref={wrapRef}
        className="relative h-[calc(100vh-330px)] min-h-[440px] overflow-auto p-3"
      >
        {error ? <div className="p-4 text-xs text-red-600">{error}</div> : null}
        <div className="relative mx-auto w-full">
          <canvas
            ref={canvasRef}
            className="block h-auto max-w-none bg-white shadow-soft"
            style={{ width: `${zoom * 100}%` }}
          />
          {overlay ? (
            <div
              className="pointer-events-none absolute border-2 border-red-500 bg-red-500/10"
              style={overlay}
              title={label}
            />
          ) : null}
        </div>
      </div>
    </div>
  );
}
