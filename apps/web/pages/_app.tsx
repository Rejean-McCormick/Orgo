import type { AppProps } from "next/app";
import { useRouter } from "next/router";
import { useEffect } from "react";
import { installAccessibility } from "../src/koa-accessibility.mjs";
import "../public/facet/tokens.css";
import "../src/styles.css";

export default function App({ Component, pageProps }: AppProps) {
  const { pathname } = useRouter();
  useEffect(() => {
    document.documentElement.lang = pathname === "/education-session" ? "fr-CA" : "en-CA";
  }, [pathname]);
  useEffect(() => installAccessibility(), []);

  return <Component {...pageProps} />;
}
