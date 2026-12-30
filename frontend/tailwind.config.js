/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#071529",
          900: "#0B1F3A",
          800: "#122C4F",
          700: "#1B3B66",
        },
      },
    },
  },
  plugins: [],
};
