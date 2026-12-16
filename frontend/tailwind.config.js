/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#0a1120",
          900: "#0f172a",
          800: "#1e293b",
          700: "#334155",
        },
        certin: {
          blue: "#1f4e79",
          accent: "#0ea5e9",
        },
      },
    },
  },
  plugins: [],
};
