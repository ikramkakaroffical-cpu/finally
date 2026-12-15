import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        terminal: {
          bg: "#0d1117",
          panel: "#121821",
          raised: "#1a2230",
          border: "#2a3340",
          muted: "#7d8896",
          text: "#d6dde6",
        },
        accent: "#ecad0a",
        primary: "#209dd7",
        secondary: "#753991",
        up: "#26a69a",
        down: "#ef5350",
      },
      fontFamily: {
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
