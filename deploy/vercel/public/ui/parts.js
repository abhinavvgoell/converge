// Mechanical portraits share the graphite housing and orange spacer from the landing page.
export function part(role) {
  const faces = {
    backend:
      '<path d="M15 28H63V50Q39 64 15 50Z" fill="url(#steel)"/><path d="M15 35Q39 49 63 35M15 43Q39 57 63 43" stroke="#30332e" fill="none" stroke-width="2"/><ellipse cx="39" cy="28" rx="24" ry="8" fill="#dddeda"/><ellipse cx="39" cy="28" rx="13" ry="4" fill="#393b37"/>',
    frontend:
      '<rect x="11" y="17" width="55" height="41" rx="6" fill="url(#steel)"/><rect x="16" y="22" width="45" height="30" rx="3" fill="#232723"/><path d="M22 30H55M22 36H31V44H22ZM35 36H55M35 42H50" fill="none" stroke="#f0f0e9" stroke-width="2"/>',
    contract:
      '<path d="M18 17H51L61 28V58H18Z" fill="url(#steel)"/><path d="M51 17V28H61M26 34H53M26 41H53M26 48H44" stroke="#41433d" stroke-width="2" fill="none"/>',
    integration:
      '<path d="M60 23A25 25 0 1 0 60 53" stroke="url(#steel)" stroke-width="12" fill="none"/><path d="M46 29L55 38 46 47M55 38H30" stroke="#ff651f" stroke-width="4" fill="none"/>',
    checks:
      '<circle cx="39" cy="38" r="25" fill="url(#steel)"/><circle cx="39" cy="38" r="19" fill="#292d27"/><path d="M27 38L35 46 51 29" stroke="#f6f5ed" stroke-width="4" fill="none"/>',
  };
  return (
    '<svg aria-hidden="true" viewBox="0 0 84 78"><ellipse cx="41" cy="69" rx="29" ry="4" fill="#22251f18"/><circle cx="44" cy="36" r="31" fill="#232621"/><circle cx="41" cy="37" r="30" fill="#f65309"/><circle cx="38" cy="38" r="30" fill="#383c36"/>' +
    faces[role] +
    "</svg>"
  );
}

export const metal =
  '<svg width="0" height="0" aria-hidden="true"><defs><linearGradient id="steel" x2="1" y2=".35"><stop stop-color="#858883"/><stop offset=".42" stop-color="#f6f6f0"/><stop offset=".7" stop-color="#adafa9"/><stop offset="1" stop-color="#cecec6"/></linearGradient></defs></svg>';
