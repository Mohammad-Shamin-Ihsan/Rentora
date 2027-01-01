/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./src/**/*.{html,ts}",
  ],
  theme: {
    extend: {
      colors: {
        // Monochrome + one accent (craft rule: "at most 1 accent, used on no
        // more than 3 element types"). bg/surface/border/text/muted are near-
        // black / off-white steps; `accent` (a warm clay, not a purple/pink
        // gradient) is the only colour, reserved for CTA fills, a dot, a glyph.
        rentora: {
          bg:          '#0a0a0a',
          surface:     '#141416',
          'surface-2': '#1a1a1d',
          border:      '#262629',
          // `primary`/`secondary` are old names from the pre-redesign palette,
          // kept so untouched templates (not yet redesigned page by page)
          // still resolve to something correct: both now point at the one
          // accent, so an old `from-primary to-secondary` "gradient" renders
          // as a flat accent fill instead of breaking contrast or reviving
          // the banned purple/pink look.
          primary:     '#c2673f',
          secondary:   '#c2673f',
          accent:      '#c2673f',
          'accent-2':  '#e08a5c',
          text:        '#f2f1ed',
          muted:       '#8a8a8e',
        }
      },
      fontFamily: {
        display: ['"Space Grotesk"', 'sans-serif'],
        sans: ['Inter', 'sans-serif'],
      },
      borderRadius: {
        card: '28px',
      },
      transitionTimingFunction: {
        entrance: 'cubic-bezier(0.22,1,0.36,1)',
        state: 'cubic-bezier(0.4,0,0.2,1)',
      },
    },
  },
  plugins: [],
}