import type { NextConfig } from "next";

// "export": plain files and no server, so the page opens at once, also while the API is asleep.
const config: NextConfig = { output: "export" };

export default config;
