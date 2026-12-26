// Deterministic, non-routable urban fabric in local metres. No remote map requests.
export function terrain() {
  const c = document.createElement("canvas");
  c.width = c.height = 3072;
  const p = c.getContext("2d")!;
  let seed = 417;
  const rand = () =>
    (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  p.fillStyle = "#142331";
  p.fillRect(0, 0, 3072, 3072);
  p.translate(1536, 1536);
  function district(x: number, y: number, w: number, h: number, a: number) {
    p.save();
    p.beginPath();
    p.rect(x, y, w, h);
    p.clip();
    p.translate(x + w / 2, y + h / 2);
    p.rotate(a);
    for (let i = -16; i < 17; i++)
      for (let j = -16; j < 17; j++) {
        const x = i * 128,
          y = j * 85;
        p.fillStyle = "#283a4a";
        p.fillRect(x, y, 126, 82);
        p.fillStyle = rand() < 0.09 ? "#173837" : "#192938";
        p.fillRect(x + 3, y + 3, 120, 77);
        if (p.fillStyle === "#173837") continue;
        for (let b = 0; b < 18; b++) {
          p.fillStyle = rand() > 0.4 ? "#203241" : "#233545";
          p.fillRect(
            x + 6 + (b % 6) * 19,
            y + 7 + Math.floor(b / 6) * 24,
            9 + rand() * 9,
            13 + rand() * 9,
          );
        }
        if (i % 4 === 0) {
          p.fillStyle = "#394b59";
          p.fillRect(x - 4, y, 9, 85);
        }
        if (j % 5 === 0) {
          p.fillStyle = "#344959";
          p.fillRect(x, y - 4, 128, 9);
        }
      }
    p.restore();
  }
  district(-1536, -1536, 3100, 3100, -0.21);
  district(-430, -220, 950, 1700, 0.085);
  district(-1536, 90, 1120, 1400, 0.35);
  district(535, -1536, 1150, 3072, 0.48);
  function road(path: string, width: number, color: string, inner?: string) {
    p.strokeStyle = color;
    p.lineWidth = width;
    p.stroke(new Path2D(path));
    if (inner) road(path, width - 4, inner);
  }
  road(
    "M-1600 720 C -750 300 330 750 690 370 S 950 70 1650 -60",
    110,
    "#193d49",
    "#13425a",
  );
  road(
    "M-1560 -690 L -620 -285 Q-480 -210 -350 -225 L 400 -325 Q580 -340 660 -125 L 940 1200",
    19,
    "#162636",
    "#465967",
  );
  road(
    "M-160 -1300 L-280 -450 Q-300 -230 -350 -110 L-491 40 Q-620 180 -490 302 L-30 960",
    23,
    "#172937",
    "#415765",
  );
  road(
    "M-1300 680 Q -780 140 -480 130 L410 245 Q520 256 680 110 L1500 -630",
    14,
    "#162532",
    "#425563",
  );
  road(
    "M230 -1200 L160 -370 Q145 -90 240 0 L590 355 L1250 1300",
    21,
    "#152634",
    "#455767",
  );
  return c.toDataURL();
}
