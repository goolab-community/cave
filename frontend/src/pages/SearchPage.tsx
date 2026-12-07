import { type FormEvent, useEffect, useState } from "react";

import { type SearchResult, useApi } from "../api";
import { ItemThumb, LocationTrail, Status } from "../components";
import { boxLabel, formatQuantity, hasStock, specSummary } from "../format";
import { Link, navigate, useLocation } from "../router";

export function SearchPage() {
  const { params } = useLocation();
  const query = params.get("q") ?? "";
  const [text, setText] = useState(query);
  useEffect(() => setText(query), [query]);

  const results = useApi<SearchResult[]>(
    query.trim() ? `/search?q=${encodeURIComponent(query.trim())}` : null,
  );

  function submit(event: FormEvent) {
    event.preventDefault();
    const next = text.trim();
    navigate(next ? `/?q=${encodeURIComponent(next)}` : "/", { replace: query === next });
  }

  return (
    <>
      <form className="search" role="search" onSubmit={submit}>
        <label className="visually-hidden" htmlFor="search">
          Search the catalogue
        </label>
        <input
          id="search"
          type="search"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="10k 0805, multimeter, part number…"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          enterKeyHint="search"
        />
        <button type="submit">Search</button>
      </form>

      {!query.trim() ? (
        <p className="muted hint">
          Search by name, alias, value (<code>10k</code>, <code>10 kΩ</code>), package (
          <code>0805</code>), category, or manufacturer part number.
        </p>
      ) : (
        <Status loading={results.loading && !results.data} error={results.error}>
          {results.data?.length === 0 && <p className="muted">No Items match “{query}”.</p>}
          <ul className="results">
            {results.data?.map((result) => (
              <ResultCard key={result.item.id} result={result} />
            ))}
          </ul>
        </Status>
      )}
    </>
  );
}

function ResultCard({ result }: { result: SearchResult }) {
  const { item, locations, available } = result;
  const unit = item.stock_unit;
  const specs = specSummary(item.specifications);

  return (
    <li className={available ? "card result" : "card result result--unavailable"}>
      <div className="result__head">
        <ItemThumb url={item.image_url} size={56} />
        <div className="result__title">
          <Link className="result__name" to={`/items/${item.id}`}>
            {item.name}
          </Link>
          {(specs || item.manufacturer_part_number) && (
            <p className="result__meta">
              {specs}
              {specs && item.manufacturer_part_number && " · "}
              {item.manufacturer_part_number && <code>{item.manufacturer_part_number}</code>}
            </p>
          )}
        </div>
        <span className="result__total">{formatQuantity(item.total_quantity, unit)}</span>
      </div>

      {locations.length > 0 && (
        <ul className="locations" aria-label={`Locations of ${item.name}`}>
          {locations.map((entry) => {
            const stocked = hasStock(entry.quantity);
            return (
              <li key={entry.id}>
                <Link
                  className={stocked ? "location" : "location location--empty"}
                  to={`/boxes/${encodeURIComponent(entry.box.code)}?entry=${entry.id}`}
                >
                  <span className="location__box">{boxLabel(entry.box, entry.compartment)}</span>
                  <span className="location__path">
                    <LocationTrail box={entry.box} linked={false} />
                    {entry.box.description && ` · ${entry.box.description}`}
                  </span>
                  <span className="location__qty">
                    {stocked ? formatQuantity(entry.quantity, unit) : "none left"}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}

      {!available && (
        <p className="result__status">
          {locations.length === 0 ? "Not placed in any Box." : "No stock available."}{" "}
          <Link to={`/items/${item.id}#assign`}>Assign stock</Link>
        </p>
      )}
    </li>
  );
}
