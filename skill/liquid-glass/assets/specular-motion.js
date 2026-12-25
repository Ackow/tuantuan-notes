/**
 * VibeCoding Liquid Glass — 零依赖动态镜面高光随动脚本
 * 自动为所有带 [data-lg-specular] 属性的玻璃容器绑定柔和光斑跟踪，
 * 并严格尊重系统 prefers-reduced-motion 无障碍设置。
 */
(function initLiquidGlassSpecular() {
  if (typeof window === "undefined" || typeof document === "undefined") return;

  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduceMotion) return;

  const surfaces = document.querySelectorAll("[data-lg-specular]");
  surfaces.forEach((el) => {
    el.addEventListener("pointermove", (event) => {
      const rect = el.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const y = event.clientY - rect.top;
      el.style.setProperty("--lg-x", `${x.toFixed(1)}px`);
      el.style.setProperty("--lg-y", `${y.toFixed(1)}px`);
      el.style.setProperty("--lg-spot-opacity", "1");
    });

    el.addEventListener("pointerleave", () => {
      el.style.setProperty("--lg-spot-opacity", "0");
    });
  });
})();
