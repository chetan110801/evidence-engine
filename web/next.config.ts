import type { NextConfig } from "next";

const config: NextConfig = {
  output: "export", // plain files and no server: the page opens at once, also while the API is asleep
  trailingSlash: true, // lab/index.html, which every file server finds under /lab/
};

export default config;
