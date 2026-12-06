import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    allowedHosts: ["clear-symbols-tease.loca.lt", "wicked-turtle-96.loca.lt", "breezy-zebras-leave.loca.lt"],
  },
});
