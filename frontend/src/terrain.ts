// Synthetic non-navigable land cover in the same local metre frame as the roads.
// Both renderers consume the same bounded, offline raster.
import type { Snap } from "./domain";

const tiles = new Map<string, { image: string; extent: number }>();
export function terrain(s: Snap) {
  const cached = tiles.get(s.graph);
  if (cached) return cached;
  const { district, orientation, roads, gps } = s.scene;
  const extent = Math.ceil(
    Math.max(
      2050,
      ...roads.flatMap((r) =>
        r.points.map(([lat, lon]) =>
          Math.max(
            Math.abs(lon - gps[1]) * 160000,
            Math.abs(lat - gps[0]) * 440000,
          ),
        ),
      ),
    ),
  );
  const c = document.createElement("canvas");
  c.width = c.height = 2048;
  const p = c.getContext("2d", { alpha: false })!;
  let seed = parseInt(s.graph.slice(0, 8), 16);
  const rand = () =>
    (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  const pick = (colors: string[]) => colors[Math.floor(rand() * colors.length)];
  const is = (...kinds: string[]) => kinds.includes(district);
  const night = is("night village");
  const farm = is(
    "fields",
    "orchards",
    "rail village",
    "twin bridges",
    "wetlands",
    "night village",
    "riverbank",
  );
  const warehouse = is("industrial", "rail yard", "work zone", "tollway");
  const sparse = farm || is("hills", "expressway");
  const green = night ? "#14282c" : "#193e39";
  function box(x: number, y: number, w: number, h: number, color: string) {
    p.fillStyle = color;
    p.fillRect(x, y, w, h);
  }
  function dot(x: number, y: number, r: number, color: string) {
    p.fillStyle = color;
    p.beginPath();
    p.arc(x, y, r, 0, 2 * Math.PI);
    p.fill();
  }
  function line(d: string, width: number, color: string, dash: number[] = []) {
    p.setLineDash(dash);
    p.lineWidth = width;
    p.strokeStyle = color;
    p.stroke(new Path2D(d));
    p.setLineDash([]);
  }
  function street(d: string, w = 12) {
    line(d, w + 5, "#112432");
    line(d, w, sparse ? "#405454" : "#405365");
    if (w >= 17) line(d, 1.8, "#6a7984", [12, 9]);
  }
  function river(d: string, w: number) {
    line(d, w + 58, "#1c423c");
    line(d, w + 15, "#326066");
    line(d, w, "#12506a");
    line(d, w * 0.73, "#114861");
  }
  function trees(x: number, y: number, w: number, h: number, count: number) {
    for (let i = 0; i < count; i++)
      dot(
        x + rand() * w,
        y + rand() * h,
        4 + rand() * 9,
        pick(["#1d4841", "#24504a", "#163936", "#23473e"]),
      );
  }
  const size = extent * 1.55;
  p.translate(1024, 1024);
  p.scale(1024 / extent, 1024 / extent);
  p.rotate((-orientation * Math.PI) / 180);
  box(-size, -size, 2 * size, 2 * size, sparse ? "#1c3435" : "#162736");
  p.lineCap = "round";
  p.lineJoin = "round";

  function blocks(
    x: number,
    y: number,
    w: number,
    h: number,
    angle: number,
    scale: number,
  ) {
    p.save();
    p.beginPath();
    p.rect(x, y, w, h);
    p.clip();
    p.translate(x + w / 2, y + h / 2);
    p.rotate(angle);
    p.scale(scale, scale);
    const nx = Math.ceil((w + h * 0.6) / scale / 255) + 1,
      ny = Math.ceil((h + w * 0.6) / scale / 190) + 1;
    for (let i = -nx; i <= nx; i++)
      for (let j = -ny; j <= ny; j++) {
        const x = i * 128,
          y = j * 95;
        box(x, y, 128, 95, "#324555");
        const park = rand() < (is("gardens", "campus") ? 0.32 : 0.085);
        box(x + 3, y + 3, 122, 89, park ? green : "#182835");
        if (park) {
          trees(x + 10, y + 10, 108, 72, 15);
          continue;
        }
        if (warehouse || is("campus")) {
          const roof = pick(["#2c4151", "#2d3e50", "#334958", "#354251"]);
          box(x + 11, y + 11, 60 + rand() * 35, 28, roof);
          box(x + 11, y + 45, 38 + rand() * 64, 35, roof);
          for (let k = 0; k < 9; k++)
            box(x + 108, y + 13 + k * 8, 8, 3, "#415265");
        } else {
          for (let k = 0; k < 20; k++) {
            const u = x + 7 + (k % 5) * 23,
              v = y + 7 + Math.floor(k / 5) * 20;
            box(
              u,
              v,
              12 + rand() * 10,
              9 + rand() * 10,
              pick(["#24394a", "#273c4b", "#203546", "#2c3e4e"]),
            );
          }
        }
        if (i % 4 === 0) box(x - 4, y, 10, 95, "#425463");
        if (j % 4 === 0) box(x, y - 4, 128, 9, "#384c5d");
      }
    p.restore();
  }

  if (sparse) {
    p.save();
    p.rotate(rand() * 0.52 - 0.26);
    const plots = [
      "#223e39",
      "#29453b",
      "#1f3936",
      "#283f3c",
      "#263c35",
      "#2a4641",
      "#293f43",
    ];
    for (let y = -size; y < size; y += 145) {
      for (let x = -size - rand() * 180; x < size;) {
        const w = 70 + rand() * 210;
        box(x, y, w - 5, 140, pick(plots));
        if (is("orchards") && Math.abs(x) < 1250 && Math.abs(y) < 980) {
          for (let i = 12; i < w - 5; i += 22)
            for (let j = 12; j < 140; j += 22) dot(x + i, y + j, 6, "#183732");
        } else {
          for (let i = 12; i < w - 6; i += 14)
            box(x + i, y + 4, 1.5, 132, "#89a96019");
          if (rand() < 0.24) trees(x, y, w - 8, 125, 42);
        }
        x += w;
      }
    }
    p.restore();
    const ox = -400 - rand() * 470;
    blocks(ox, -580, 390, 300, 0.15, 1.1);
    blocks(80, 125, 490, 310, -0.18, 1.2);
    if (is("expressway")) blocks(-1530, 170, 820, 580, -0.08, 1.8);
    for (let i = 0; i < 5; i++) {
      const x = -1300 + 590 * i + rand() * 190;
      line("M" + x + " -2300 q -210 1280 50 1950 t -120 2750", 7, "#425753");
    }
  } else {
    const tilt = is("old town")
      ? 0.39
      : is("industrial")
        ? 0.045
        : rand() * 0.32 - 0.16;
    blocks(-size, -size, 2 * size, 2 * size, tilt, warehouse ? 1.75 : 1.28);
    const seam = -540 + rand() * 800;
    blocks(seam, -380, 1380, 1170, tilt - 0.37, is("old town") ? 0.72 : 1);
    blocks(-1660, 185, 1040, 925, 0.23, 1.52);
    street(
      "M-2200 -950 L-900 -525 Q-810 -500 -660 -480 L415 -350 Q645 -320 760 -25 L1185 1600",
      16,
    );
    street("M-1980 865 L-870 345 Q-630 245 -320 390 L215 615 L1750 535", 14);
  }
  if (is("rail village", "rail yard")) {
    for (const d of [
      "M-510 2200 L-360 370 Q-335 160 -275 0 L260 -2300",
      ...(is("rail yard")
        ? ["M-515 2200 L-398 165 Q-388 8 -255 -455 L260 -2300"]
        : []),
    ]) {
      line(d, 29, "#1b2429");
      line(d, 22, "#667072", [3, 10]);
      line(d, 12, "#91a09e");
      line(d, 8, "#273339");
    }
  }
  if (is("riverbank", "twin bridges", "wetlands")) {
    river(
      is("wetlands")
        ? "M-280 -2400 C-480 -870 65 -720 -235 -235 S-305 840 670 2300"
        : "M-495 -2350 C 1180 -915 -480 -620 0 0 S -970 1050 525 2350",
      is("wetlands") ? 158 : 103,
    );
    if (is("wetlands")) river("M-210 -240 C-660 155 -585 710 -1750 800", 48);
  }
  if (is("canal", "boulevard", "work zone"))
    river(
      is("canal")
        ? "M-1850 530 L-855 220 Q-685 165 -360 240 L2120 1030"
        : "M-2300 870 Q-950 55 -455 425 T1700 110",
      is("canal") ? 74 : 123,
    );
  if (is("campus", "gardens", "old town")) {
    p.save();
    p.translate(-255, 50);
    for (let i = 0; i < 3; i++) {
      const x = -650 + i * 530,
        y = i % 2 ? 245 : -490;
      box(x, y, 325, 224, green);
      trees(x, y, 325, 224, 80);
      if (is("campus")) {
        box(x + 62, y + 39, 178, 123, "#455364");
        box(x + 132, y + 52, 34, 96, "#b9d3ce");
        box(x + 102, y + 84, 94, 33, "#b9d3ce");
      } else if (is("gardens")) {
        dot(x + 155, y + 110, 90, "#1e5564");
        dot(x + 157, y + 107, 79, "#18485d");
      }
    }
    p.restore();
  }
  if (is("hills")) {
    for (let i = 0; i < 25; i++) {
      const r = 230 + i * 32;
      for (const sign of [-1, 1])
        line(
          "M-2100 " +
            sign * r +
            " q900 " +
            -sign * r * 0.93 +
            " 1500 0 t 1750 0 t 1400 0",
          3,
          "#59736388",
        );
    }
  }
  if (is("interchange", "expressway", "tollway")) {
    street("M-1600 530 Q-600 350 0 470 T1900 540", 22);
    street("M-1620 565 Q-600 385 0 505 T1900 575", 22);
    if (is("interchange")) {
      street("M-740 -2000 Q-1000 -220 -490 455 T-165 1900", 20);
      street("M-475 475 C-690 180 -815 560 -650 545 Q-230 475 -255 735", 13);
    }
    if (is("tollway")) {
      for (let i = 0; i < 6; i++) box(-38, -156 + i * 17, 80, 10, "#746b59");
    }
  }
  if (night) {
    box(-size, -size, 2 * size, 2 * size, "#07142990");
    for (let i = 0; i < 140; i++)
      dot(
        -1100 + rand() * 2000,
        -650 + rand() * 1300,
        2 + rand() * 2,
        "#f0bc6d90",
      );
  }
  const result = { image: c.toDataURL("image/jpeg", 0.86), extent };
  if (tiles.size >= 3) tiles.delete(tiles.keys().next().value!);
  tiles.set(s.graph, result);
  return result;
}
