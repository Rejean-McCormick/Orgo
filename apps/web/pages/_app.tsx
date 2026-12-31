import type { AppProps } from "next/app";
import "../public/facet/tokens.css";
import "../src/styles.css";
export default function App({ Component, pageProps }: AppProps) {
  return <Component {...pageProps} />;
}
