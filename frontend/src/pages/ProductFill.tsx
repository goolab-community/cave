import { useState } from "react";

import { type AiUsage, api, type ProductDraft, type ProductSite, useApi } from "../api";
import { useAction } from "../components";
import { formatDollars, isWebUrl } from "../format";

/**
 * "Fill from a product page" on the New Item form: the API reads a marketplace
 * page and, when AI matching is on, matches it to this catalogue's Categories,
 * stock units, and specification names. Nothing is saved; the form shows the
 * draft for review.
 */
export function ProductFill({ onFill }: { onFill: (result: ProductDraft) => void }) {
  const sites = useApi<ProductSite[]>("/product-pages/sites");
  const usage = useApi<AiUsage>("/ai/usage");
  const [url, setUrl] = useState("");
  const [result, setResult] = useState<ProductDraft>();
  const action = useAction();
  const siteNames = sites.data?.map((site) => site.name).join(", ");

  function fill() {
    if (!isWebUrl(url)) {
      action.setError("Paste the product page's address, starting with https://");
      return;
    }
    void action.run(async () => {
      const filled = await api.post<ProductDraft>("/product-pages/draft", { url: url.trim() });
      setResult(filled);
      usage.setData(filled.usage);
      onFill(filled);
    });
  }

  return (
    <section className="card form product-fill">
      <h2>Fill from a product page</h2>
      <p className="muted small">
        Paste a product link{siteNames ? ` from ${siteNames}` : ""} to fill in the fields below.
        Check them before creating the Item; nothing is saved until then.
      </p>
      <div className="inline-form">
        <input
          type="url"
          inputMode="url"
          aria-label="Product page address"
          placeholder="https://www.lcsc.com/product-detail/C25804.html"
          value={url}
          spellCheck={false}
          onChange={(event) => setUrl(event.target.value)}
          onKeyDown={(event) => {
            // Enter fills the form instead of submitting it.
            if (event.key === "Enter") {
              event.preventDefault();
              if (url.trim() && !action.pending) fill();
            }
          }}
        />
        <button
          type="button"
          className="secondary"
          disabled={!url.trim() || action.pending}
          onClick={fill}
        >
          {action.pending ? "Reading…" : "Fill"}
        </button>
      </div>
      {usage.data && <AiUsageLine usage={usage.data} />}
      {action.error && (
        <p className="notice notice--error" role="alert">
          {action.error}
        </p>
      )}
      {result && !action.pending && <FillResult result={result} />}
    </section>
  );
}

function AiUsageLine({ usage }: { usage: AiUsage }) {
  if (!usage.configured)
    return (
      <p className="muted small">
        AI matching is off, so fields keep the page&apos;s own names. Set ANTHROPIC_API_KEY on the
        server to match them to this catalogue.
      </p>
    );
  return (
    <p className="muted small">
      AI matching: {usage.today_requests} of {usage.daily_limit} today ·{" "}
      {formatDollars(usage.month_cost)} of {formatDollars(usage.monthly_budget)} this month
    </p>
  );
}

function FillResult({ result }: { result: ProductDraft }) {
  const { product, ai } = result;
  const source = [product.site, product.supplier_part_number].filter(Boolean).join(" ");
  // The site's own facts, for comparing with the filled-in fields.
  const rows: [string, string][] = [
    ...(product.manufacturer ? [["Manufacturer", product.manufacturer] as [string, string]] : []),
    ...(product.category_path.length
      ? [["Category", product.category_path.join(" › ")] as [string, string]]
      : []),
    ...product.attributes.map((a): [string, string] => [a.name, a.value]),
  ];
  return (
    <>
      {ai.used ? (
        <p className="notice" role="status">
          Filled from {source}, matched to this catalogue by AI. Check every field before creating.
        </p>
      ) : (
        <p className="notice notice--warning" role="status">
          Filled from {source}. {ai.message}. Choose the Category and stock unit, and check the
          specification names.
        </p>
      )}
      {ai.warnings.map((warning) => (
        <p className="notice notice--warning" key={warning}>
          {warning}
        </p>
      ))}
      <details className="product-fill__page">
        <summary className="small">
          What {product.site} lists ({product.attributes.length} specifications)
        </summary>
        <dl className="product-fill__table small">
          {rows.map(([name, value], index) => (
            <div key={index} className="product-fill__row">
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </details>
    </>
  );
}
