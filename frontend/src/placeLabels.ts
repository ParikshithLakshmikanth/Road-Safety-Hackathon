// Both map engines put a zero-size marker at the geographical anchor.
// Move only the caption, connecting it to the anchor with a leader line.
export function placeLabels(root: HTMLElement) {
  const area = root.closest(".mapbox") ?? root;
  const bounds = root.getBoundingClientRect();
  const nodes = (sel: string) =>
    Array.from(area.querySelectorAll<HTMLElement>(sel));
  const fixed = nodes(
    ".maptools,.mapoverlay,.legend,.gps,.fork,.attr,.leaflet-control-zoom,.maplibregl-ctrl-group",
  ).map((e) => e.getBoundingClientRect());
  const taken = [...fixed];
  const clear = (r: DOMRect) =>
    r.left >= bounds.left + 4 &&
    r.right <= bounds.right - 4 &&
    r.top >= bounds.top + 4 &&
    r.bottom <= bounds.bottom - 4 &&
    !taken.some(
      (o) =>
        o.left < r.right + 5 &&
        o.right > r.left - 5 &&
        o.top < r.bottom + 5 &&
        o.bottom > r.top - 5,
    );
  const labels = [
    ".unitpin",
    ".pin",
    ".forklabel",
    ".tag",
    ".poi",
    ".travel-arrow",
  ].flatMap(nodes);
  for (const e of labels) {
    e.style.translate = "";
    e.style.visibility = "";
  }
  const batch = labels.map((e) => ({
    e,
    anchor: e.parentElement!.getBoundingClientRect(),
    box: e.getBoundingClientRect(),
  }));
  for (const { e, anchor, box } of batch) {
    const x = anchor.x,
      y = anchor.y,
      w = box.width,
      h = box.height;
    if (
      !w ||
      x < bounds.left ||
      x > bounds.right ||
      y < bounds.top ||
      y > bounds.bottom
    )
      continue;
    if (e.matches(".travel-arrow")) {
      if (!clear(box)) e.style.visibility = "hidden";
      continue;
    }
    const top = e.matches(".upper,.forklabel") ? -h - 21 : 21;
    const options = [
      [box.x - x, box.y - y],
      [18, top],
      [-w - 18, top],
      [-w / 2, -h - 27],
      [-w / 2, 27],
      [23, -h / 2],
      [-w - 23, -h / 2],
    ];
    for (const r of [1, 2, 3]) {
      for (const dx of [-w / 2, 16, -w - 16, w + 28, -2 * w - 28]) {
        options.push([dx, -r * (h + 10) - 14], [dx, r * (h + 10) + 14 - h]);
      }
    }
    let rect = options
      .map(([u, v]) => new DOMRect(x + u, y + v, w, h))
      .find(clear);
    // A small viewport can have only narrow gaps between controls and vehicles.
    if (!rect && !e.matches(".poi")) {
      let best = Infinity;
      for (let u = bounds.left + 5; u + w <= bounds.right - 4; u += 8) {
        for (let v = bounds.top + 5; v + h <= bounds.bottom - 4; v += 8) {
          const distance = (u + w / 2 - x) ** 2 + (v + h / 2 - y) ** 2;
          if (distance >= best) continue;
          const trial = new DOMRect(u, v, w, h);
          if (clear(trial)) {
            rect = trial;
            best = distance;
          }
        }
      }
    }
    if (!rect) {
      if (e.matches(".poi")) e.style.visibility = "hidden";
      continue;
    }
    taken.push(rect);
    e.style.translate = rect.x - box.x + "px " + (rect.y - box.y) + "px";
    if (e.matches(".poi,.tag")) continue;
    const ox = Math.min(w, Math.max(0, x - rect.x)),
      oy = Math.min(h, Math.max(0, y - rect.y));
    const dx = x - rect.x - ox,
      dy = y - rect.y - oy;
    e.style.setProperty("--ox", ox + "px");
    e.style.setProperty("--oy", oy + "px");
    e.style.setProperty("--reach", Math.max(0, Math.hypot(dx, dy) - 4) + "px");
    e.style.setProperty("--bearing", Math.atan2(dy, dx) + "rad");
  }
}
