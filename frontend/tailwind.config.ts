import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        orange: {
          50: "#fff5ed",
          100: "#ffe8d6",
          500: "#ff7900",
          600: "#f16a00",
          700: "#c94f00",
        },
      },
      boxShadow: {
        soft: "0 2px 12px rgba(27, 38, 49, 0.045)",
      },
    },
  },
  plugins: [],
};

export default config;
