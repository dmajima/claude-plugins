// browser_evaluate に渡す関数。Navigation Timing Level 2 + Paint/LCP を 1 回分まとめて返す
async () => {
  const nav = performance.getEntriesByType('navigation')[0] || {};
  const paint = performance.getEntriesByType('paint');
  const fcp = (paint.find(p => p.name === 'first-contentful-paint') || {}).startTime ?? null;
  let lcp = null;
  const type = 'largest-contentful-paint';
  if (globalThis.PerformanceObserver?.supportedEntryTypes?.includes(type)) {
    const observer = new PerformanceObserver(list => {
      const entries = list.getEntries();
      if (entries.length) lcp = entries[entries.length - 1].startTime;
    });
    try {
      observer.observe({ type, buffered: true });
      await new Promise(resolve => setTimeout(resolve, 100));
    } finally {
      observer.disconnect();
    }
  }
  return {
    // すべてミリ秒。navigationStart を 0 とした相対値
    ttfb_ms: nav.responseStart ?? null,                       // Time To First Byte
    dom_content_loaded_ms: nav.domContentLoadedEventEnd ?? null,
    load_ms: nav.loadEventEnd ?? null,
    response_time_ms: (nav.responseEnd != null && nav.requestStart != null)
      ? (nav.responseEnd - nav.requestStart) : null,          // サーバ応答時間
    first_contentful_paint_ms: fcp,
    largest_contentful_paint_ms: lcp,
    transfer_size_bytes: nav.transferSize ?? null
  };
}
