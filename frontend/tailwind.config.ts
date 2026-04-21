import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        linkedin: {
          blue: "#0a66c2",
          "blue-dark": "#004182",
          "blue-light": "#eef6ff",
          background: "#f3f2ef",
          card: "#ffffff",
          border: "#d0d0d0",
          text: "#000000",
          muted: "#666666",
          success: "#057642",
          error: "#cc1016",
          amber: "#915907",
          teal: "#007d8a",
        },
      },
      boxShadow: {
        linkedin: "0 4px 14px rgba(0, 0, 0, 0.12)",
        "linkedin-soft": "0 2px 8px rgba(0, 0, 0, 0.08)",
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
} satisfies Config;
