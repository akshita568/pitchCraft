/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "Roboto", "sans-serif"],
      },
      colors: {
        ivory: {
          50: "#FDFCF9",
          100: "#F7F6F2",
          200: "#EFECE4",
          300: "#E4E1D6",
        },
        forest: {
          50: "#EEF4F0",
          100: "#DCE8E0",
          200: "#B8D0C1",
          500: "#2D6A4F",
          600: "#1E4D38",
          700: "#1B4332",
          800: "#143325",
          900: "#0D2319",
        },
        charcoal: {
          400: "#7A807B",
          500: "#5F6560",
          600: "#494E4A",
          700: "#343835",
          800: "#232624",
          900: "#171917",
        },
        border: {
          subtle: "#E5E3DC",
          strong: "#D4D1C7",
        },
      },
      boxShadow: {
        card: "0 1px 2px 0 rgba(23, 25, 23, 0.04)",
        elevated: "0 4px 12px -2px rgba(23, 25, 23, 0.07), 0 1px 3px 0 rgba(23, 25, 23, 0.04)",
      },
    },
  },
  plugins: [],
};
