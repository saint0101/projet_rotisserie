/** Tailwind branché sur les variables de assets/css/tokens.css (générées par tools/build_tokens.py).
 *  Réutilisable tel quel dans Django : changer `content` vers templates/**.html. */
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;
const scale = (fam, keys) => Object.fromEntries(keys.map((k) => [k, v(`c-${fam}-${k}`)]));
const S = ["50", "100", "200", "300", "400", "500", "600", "700", "800", "900", "950"];
const SEM = ["50", "100", "500", "600", "700", "900"];
const CHANNELS = ["telephone", "whatsapp", "yango", "glovo", "comptoir"];
const STATUSES = ["brouillon", "validee", "en_preparation", "prete", "partie", "livree", "echec", "annulee"];
const parts = (prefix, keys) =>
  Object.fromEntries(keys.map((k) => [k, { solid: v(`${prefix}-${k}-solid`), on: v(`${prefix}-${k}-on`), soft: v(`${prefix}-${k}-soft`), ink: v(`${prefix}-${k}-ink`) }]));

module.exports = {
  content: ["./*.html", "./{auth,operateur,cuisine,livreur,gerant,public,partials}/**/*.html", "./assets/js/*.js"],
  // Classes canal/statut construites dynamiquement en JS (TR.ch / TR.st)
  safelist: [{ pattern: /^(bg|text|border)-(ch|st)-.+-(solid|on|soft|ink)$/ }],
  theme: {
    extend: {
      colors: {
        primary: scale("primary", S),
        secondary: scale("secondary", S),
        accent: scale("accent", S),
        neutral: scale("neutral", ["0", "25", ...S]),
        success: scale("success", SEM),
        warning: scale("warning", SEM),
        danger: scale("danger", SEM),
        info: scale("info", SEM),
        ch: parts("ch", CHANNELS),
        st: parts("st", STATUSES),
        // Sémantiques (changent avec data-theme="cuisine")
        bg: v("bg"),
        surface: { DEFAULT: v("surface"), 2: v("surface-2"), 3: v("surface-3") },
        line: { DEFAULT: v("border"), strong: v("border-strong") },
        ink: { DEFAULT: v("text"), muted: v("text-muted"), brand: v("text-brand") },
        focus: v("focus"),
      },
      fontFamily: {
        display: "var(--font-display)",
        sans: "var(--font-body)",
      },
      fontSize: {
        xs: ["var(--text-xs)", { lineHeight: "1.35" }],
        sm: ["var(--text-sm)", { lineHeight: "1.45" }],
        base: ["var(--text-base)", { lineHeight: "1.5" }],
        lg: ["var(--text-lg)", { lineHeight: "1.45" }],
        xl: ["var(--text-xl)", { lineHeight: "1.3" }],
        "2xl": ["var(--text-2xl)", { lineHeight: "1.2" }],
        "3xl": ["var(--text-3xl)", { lineHeight: "1.15" }],
        "4xl": ["var(--text-4xl)", { lineHeight: "1.05" }],
        "5xl": ["var(--text-5xl)", { lineHeight: "1" }],
      },
      borderRadius: {
        sm: "var(--radius-sm)",
        DEFAULT: "var(--radius-md)",
        md: "var(--radius-md)",
        lg: "var(--radius-lg)",
        xl: "var(--radius-xl)",
        pill: "var(--radius-pill)",
      },
      boxShadow: { sm: "var(--shadow-sm)", DEFAULT: "var(--shadow-md)", md: "var(--shadow-md)", lg: "var(--shadow-lg)" },
      minHeight: { tap: "var(--tap-min)", "tap-lg": "var(--tap-primary)", "tap-xl": "var(--tap-kitchen)" },
      minWidth: { tap: "var(--tap-min)", "tap-lg": "var(--tap-primary)" },
      height: { tap: "var(--tap-min)", "tap-lg": "var(--tap-primary)", "tap-xl": "var(--tap-kitchen)" },
      transitionTimingFunction: { brand: "var(--ease)" },
    },
  },
  plugins: [],
};
