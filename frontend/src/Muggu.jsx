// Muggu.jsx - a chukkala muggu (dot rangoli) drawn in "rice flour" on the dark ground of the title.
//
// Like the drawings in front of Telugu homes: a diamond of dots, and around every dot a ring of
// four petals. The lines draw themselves once when the page opens, from the centre outwards
// (the page's one animation; switched off for people who ask their device for reduced motion).

const STEP = 28; // distance between dots, in SVG units
const SIZE = 3;  // dots from the centre to the tip of the diamond

function petal(cx, cy, dx, dy) {
  // a leaf shape from the dot towards (dx, dy), half a step long
  const tx = cx + dx * STEP * 0.5;
  const ty = cy + dy * STEP * 0.5;
  const bend = STEP * 0.22;
  const nx = -dy * bend;
  const ny = dx * bend;
  return `M ${cx} ${cy} Q ${(cx + tx) / 2 + nx} ${(cy + ty) / 2 + ny} ${tx} ${ty} Q ${(cx + tx) / 2 - nx} ${(cy + ty) / 2 - ny} ${cx} ${cy}`;
}

export default function Muggu({ className }) {
  const dots = [];
  for (let i = -SIZE; i <= SIZE; i++) {
    for (let j = -SIZE; j <= SIZE; j++) {
      if (Math.abs(i) + Math.abs(j) <= SIZE) dots.push([i, j]);
    }
  }
  const half = (SIZE + 1) * STEP;
  return (
    <svg className={className} viewBox={`${-half} ${-half} ${half * 2} ${half * 2}`} aria-hidden="true">
      {/* the loops: a circle through the four neighbouring half-way points, and four petals */}
      {dots.map(([i, j]) => {
        const cx = i * STEP;
        const cy = j * STEP;
        const ring = Math.abs(i) + Math.abs(j); // 0 = centre; used to draw from the centre out
        return (
          <g key={`${i},${j}`} className="muggu-loop" style={{ "--ring": ring }}>
            <circle cx={cx} cy={cy} r={STEP * 0.5} pathLength="1" />
            {[[1, 1], [1, -1], [-1, 1], [-1, -1]].map(([dx, dy]) => (
              <path key={`${dx}${dy}`} d={petal(cx, cy, dx * 0.71, dy * 0.71)} pathLength="1" />
            ))}
          </g>
        );
      })}
      {/* the outer line around the whole diamond */}
      <path
        className="muggu-loop"
        style={{ "--ring": SIZE + 1 }}
        pathLength="1"
        d={`M 0 ${-half + 6} L ${half - 6} 0 L 0 ${half - 6} L ${-half + 6} 0 Z`}
      />
      {dots.map(([i, j]) => (
        <circle key={`d${i},${j}`} className="muggu-dot" cx={i * STEP} cy={j * STEP} r="2.6" />
      ))}
    </svg>
  );
}
