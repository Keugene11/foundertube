(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const main = $("#main"), side = $("#side");
  const PAGE = 48;
  let DB = null, byId = new Map(), shardCache = new Map(), SHARDS = 64;
  // founder shows: full catalogs of founder/VC channels + tech news shows (data/shows.json)
  let SH = { shows: [], videos: [] }, shById = new Map(), showByKey = new Map(), sdCache = new Map();
  const vid = id => byId.get(id) || shById.get(id);
  const showOf = v => v && v.sh ? showByKey.get(v.sh) : null;
  const chName = v => showOf(v)?.n || v.c;

  // ---------- storage (best effort) ----------
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
  };
  let history = store.get("ft-history", []);   // [{id, at}]
  let saved = new Set(store.get("ft-saved", []));
  let hidden = new Set(store.get("ft-hidden", []));
  const seen = () => new Set(history.map(h => h.id));

  // ---------- helpers ----------
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtDur = s => { if (!s) return ""; const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); };
  const fmtN = n => n == null ? "" : n >= 1e9 ? (n / 1e9).toFixed(1).replace(/\.0$/, "") + "B" : n >= 1e6 ? (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M" : n >= 1e3 ? (n / 1e3).toFixed(n >= 1e4 ? 0 : 1).replace(/\.0$/, "") + "K" : String(n);
  const yr = v => v.u ? v.u.slice(0, 4) : new Date(v.f * 1000).getFullYear();
  const ago = t => { const d = (Date.now() / 1000 - t) / 86400; if (d < 1) return "today"; if (d < 30) return Math.floor(d) + "d ago"; if (d < 365) return Math.floor(d / 30) + "mo ago"; const y = Math.floor(d / 365); return y + (y === 1 ? " year ago" : " years ago"); };
  const hue = s => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h % 360; };
  const avatar = (name, cls = "av") => `<div class="${cls}" style="background:hsl(${hue(name || "?")} 55% 45%)">${esc((name || "?").replace(/^@/, "")[0]?.toUpperCase() || "?")}</div>`;
  // the frame from the middle of the video, not the clickbait thumbnail
  const thumb = id => `https://i.ytimg.com/vi/${id}/hq2.jpg`;
  const crc32 = (() => { const T = new Uint32Array(256); for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; T[i] = c >>> 0; } return s => { let c = 0xffffffff; for (let i = 0; i < s.length; i++) c = T[(c ^ s.charCodeAt(i)) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }; })();
  async function hnFor(id) {
    const s = crc32(id) % SHARDS;
    if (!shardCache.has(s)) shardCache.set(s, fetch(`data/hn/${s}.json`).then(r => r.json()).catch(() => ({})));
    return (await shardCache.get(s))[id] || { stories: [], comments: [] };
  }
  async function showDesc(id) {
    const s = crc32(id) % (SH.shards || 64);
    if (!sdCache.has(s)) sdCache.set(s, fetch(`data/sd/${s}.json`).then(r => r.json()).catch(() => ({})));
    return (await sdCache.get(s))[id] || "";
  }
  const agoU = u => u ? ago(Date.parse(u) / 1000) : "";

  const ICON = {
    home: '<path d="M3 11l9-7 9 7v9a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1z"/>',
    you: '<path d="M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.5 6.7 19.4l1.2-6L3.4 9.3l6-.7z"/>',
    fire: '<path d="M12 3s5 4.5 5 10a5 5 0 01-10 0c0-2.5 1.5-4 1.5-4S9 12 11 12c0-4 1-9 1-9z"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    hist: '<path d="M3 12a9 9 0 103-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
    save: '<path d="M6 3h12v18l-6-4-6 4z"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/>',
    dot: '<circle cx="12" cy="12" r="3"/>',
    yt: '<path d="M14 3h7v7M10 14L21 3M19 14v6a1 1 0 01-1 1H4a1 1 0 01-1-1V6a1 1 0 011-1h6"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    shuffle: '<path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>',
    news: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h10M7 12h10M7 16h6"/>',
  };
  const ic = n => `<svg viewBox="0 0 24 24">${ICON[n]}</svg>`;

  // ---------- ranking ----------
  // "Top" = HN signal (distinct people recommending + story upvotes), gently favoring videos
  // people still bring up. "For You" reweights by the topics/channels you actually watch.
  function affinity() {
    const tw = {}, cw = {};
    const now = Date.now() / 1000;
    history.slice(-200).forEach(h => {
      const v = byId.get(h.id); if (!v) return;
      const w = Math.exp(-(now - h.at) / (86400 * 14));
      tw[v.k] = (tw[v.k] || 0) + w; cw[v.c] = (cw[v.c] || 0) + w;
    });
    return { tw, cw };
  }
  function forYou() {
    const s = seen(), { tw, cw } = affinity();
    const tsum = Object.values(tw).reduce((a, b) => a + b, 0) || 1;
    const seed = Math.floor(Date.now() / 3.6e6); // reshuffles hourly
    return DB.videos.filter(v => !s.has(v.id) && !hidden.has(v.id)).map(v => {
      const t = (tw[v.k] || 0) / tsum, c = Math.min(cw[v.c] || 0, 3);
      const jitter = ((crc32(v.id + seed) % 1000) / 1000) * 0.9;
      return [Math.log1p(v.s) * (0.6 + 2.2 * t + 0.35 * c) + jitter, v];
    }).sort((a, b) => b[0] - a[0]).map(x => x[1]);
  }
  const SORTS = {
    top: { label: "Top on HN", f: (a, b) => b.s - a.s },
    recent: { label: "Recently shared", f: (a, b) => b.f - a.f },
    views: { label: "Most viewed", f: (a, b) => (b.w || 0) - (a.w || 0) },
    new: { label: "Newest uploads", f: (a, b) => (b.u || "").localeCompare(a.u || "") },
    short: { label: "Under 20 min", filter: v => v.d && v.d < 1200, f: (a, b) => b.s - a.s },
    long: { label: "Deep dives (1h+)", filter: v => v.d && v.d >= 3600, f: (a, b) => b.s - a.s },
  };
  const SHOW_SORTS = {
    latest: { label: "Latest", f: (a, b) => b.u.localeCompare(a.u) },
    views: { label: "Most viewed", f: (a, b) => b.w - a.w },
    month: { label: "Hot this month", filter: v => v.u >= isoDaysAgo(30), f: (a, b) => b.w - a.w },
    year: { label: "Best this year", filter: v => v.u >= isoDaysAgo(365), f: (a, b) => b.w - a.w },
    long: { label: "Deep dives (1h+)", filter: v => v.d >= 3600, f: (a, b) => b.u.localeCompare(a.u) },
  };
  function isoDaysAgo(n) { return new Date(Date.now() - n * 864e5).toISOString().slice(0, 10); }

  // ---------- views ----------
  function card(v, i) {
    const watched = seen().has(v.id);
    const hv = byId.get(v.id), sh = v.sh ? showOf(v) : null;
    if (sh) return `<div class="vc" tabindex="-1" data-id="${v.id}" data-i="${i}">
      <div class="thumb"><img loading="lazy" src="${thumb(v.id)}" onerror="this.onerror=null;this.src='https://i.ytimg.com/vi/${v.id}/hqdefault.jpg'" alt="">
        <span class="dur">${fmtDur(v.d)}</span>${watched ? '<span class="seen"></span>' : ""}${sh.kind === "news" ? '<span class="tag">NEWS</span>' : ""}</div>
      <div class="meta">${avatar(sh.n)}<div>
        <h3 class="t" title="${esc(v.t)}">${esc(v.t)}</h3>
        <div class="ch">${esc(sh.n)}</div>
        <div class="st">${hv ? `<span class="hn">▲ ${hv.p}</span> on HN · ` : ""}${fmtN(v.w)} views · ${agoU(v.u)}</div>
      </div></div></div>`;
    return `<div class="vc" tabindex="-1" data-id="${v.id}" data-i="${i}">
      <div class="thumb"><img loading="lazy" src="${thumb(v.id)}" onerror="this.onerror=null;this.src='https://i.ytimg.com/vi/${v.id}/hqdefault.jpg'" alt="">
        ${v.d ? `<span class="dur">${fmtDur(v.d)}</span>` : ""}${watched ? '<span class="seen"></span>' : ""}</div>
      <div class="meta">${avatar(v.c)}<div>
        <h3 class="t" title="${esc(v.t)}">${esc(v.t)}</h3>
        <div class="ch">${esc(v.c)}</div>
        <div class="st"><span class="hn">▲ ${v.p}</span> on HN${v.w ? " · " + fmtN(v.w) + " views" : ""} · ${yr(v)}</div>
      </div></div></div>`;
  }

  let gridState = null;
  function renderGrid({ title, sub = "", list, chips = true, activeTopic = null, sort = null, emptyMsg = "Nothing here yet.", pre = "" }) {
    gridState = { list, shown: 0 };
    const chipHtml = chips ? `<div class="chips">
      <a class="chip ${!activeTopic ? "on" : ""}" href="#/">All</a>
      ${DB.topics.map(([t]) => `<a class="chip ${activeTopic === t ? "on" : ""}" href="#/t/${encodeURIComponent(t)}">${esc(t)}</a>`).join("")}
    </div>` : "";
    const sortHtml = sort ? `<div class="sort">${Object.entries(sort.sorts || SORTS).map(([k, s]) =>
      `<a class="chip ${sort.key === k ? "on" : ""}" href="${sort.base}${sort.base.includes("?") ? "&" : "?"}sort=${k}">${s.label}</a>`).join("")}</div>` : "";
    main.innerHTML = `${chipHtml}${pre}<div class="head"><h2>${esc(title)}</h2><span class="sub">${sub}</span>${sortHtml}</div>
      <div class="grid" id="grid"></div>${list.length ? "" : `<div class="empty">${emptyMsg}</div>`}<button class="more" id="more" hidden>Show more</button>`;
    moreCards();
    $("#more").onclick = moreCards;
    selected = -1;
  }
  function moreCards() {
    const g = $("#grid"); if (!g || !gridState) return;
    const { list } = gridState;
    const next = list.slice(gridState.shown, gridState.shown + PAGE);
    g.insertAdjacentHTML("beforeend", next.map((v, j) => card(v, gridState.shown + j)).join(""));
    gridState.shown += next.length;
    $("#more").hidden = gridState.shown >= list.length;
  }
  // infinite scroll
  window.addEventListener("scroll", () => {
    if (!gridState || !$("#grid")) return;
    if (window.innerHeight + window.scrollY > document.body.offsetHeight - 900 && gridState.shown < gridState.list.length) moreCards();
  }, { passive: true });

  function sorted(list, key) {
    const s = SORTS[key] || SORTS.top;
    return (s.filter ? list.filter(s.filter) : list.slice()).sort(s.f);
  }

  function viewHome(params) {
    const key = params.get("sort") || "top";
    const list = sorted(DB.videos.filter(v => !hidden.has(v.id)), key);
    const perShowCount = {};
    const fresh = SH.videos.filter(v => showOf(v)?.kind === "interviews" && v.d >= 1200 && v.u >= isoDaysAgo(21) && !hidden.has(v.id))
      .sort((a, b) => b.w - a.w).filter((v, _, arr, c = (perShowCount[v.sh] = (perShowCount[v.sh] || 0) + 1)) => c <= 2).slice(0, 9);
    const pre = key === "top" && fresh.length ? `<div class="head"><h2>New founder interviews</h2>
      <span class="sub">Most watched episodes of the last 3 weeks</span><a class="chip" href="#/shows">See all ${SH.videos.length.toLocaleString()}</a></div>
      <div class="grid shelf">${fresh.map((v, i) => card(v, i)).join("")}</div><hr class="sep">` : "";
    renderGrid({ title: "Recommended on Hacker News", sub: `${DB.videos.length.toLocaleString()} videos HN users pointed to`, list, sort: { key, base: "#/" }, pre });
  }
  function viewShows(key, params) {
    const sh = key && showByKey.get(key);
    if (key && !sh) { main.innerHTML = '<div class="empty">Unknown show.</div>'; return; }
    const kind = sh ? sh.kind : params.get("kind") === "news" ? "news" : "interviews";
    const skey = params.get("sort") || "latest";
    const s = SHOW_SORTS[skey] || SHOW_SORTS.latest;
    let list = SH.videos.filter(v => !hidden.has(v.id) && (sh ? v.sh === key : showOf(v)?.kind === kind));
    if (s.filter) list = list.filter(s.filter);
    list.sort(s.f);
    const peers = SH.shows.filter(x => x.kind === kind);
    const all = kind === "news" ? "#/shows?kind=news" : "#/shows";
    const pre = `<div class="chips"><a class="chip ${!sh ? "on" : ""}" href="${all}">All ${kind === "news" ? "news shows" : "shows"}</a>
      ${peers.map(x => `<a class="chip ${key === x.k ? "on" : ""}" href="#/s/${x.k}">${esc(x.n)}</a>`).join("")}</div>`;
    const total = SH.videos.filter(v => sh ? v.sh === key : showOf(v)?.kind === kind).length;
    renderGrid({
      title: sh ? sh.n : kind === "news" ? "Tech news shows" : "Founder interviews",
      sub: sh ? `${esc(sh.b)} · ${total.toLocaleString()} episodes · <a href="https://www.youtube.com/channel/${sh.cid}" target="_blank" rel="noopener">YouTube ↗</a>`
        : kind === "news" ? `Last 4 months from ${peers.length} shows` : `${total.toLocaleString()} full episodes from ${peers.length} founder and investor shows. No clips, no shorts.`,
      list, chips: false, pre,
      sort: { key: skey, base: sh ? `#/s/${key}` : all, sorts: SHOW_SORTS },
    });
  }

  // ---------- news: live from the HN Algolia API ----------
  const ALG = "https://hn.algolia.com/api/v1/";
  const STARTUP_RX = /\b(startups?|founders?|co-?founders?|raises?|raised|raising|funding|seed|series [a-f]|yc|y combinator|acqui\w*|ipo|valuation|valued|layoffs?|laid off|unicorns?|vcs?|venture|investors?|arr|revenue|bankrupt\w*|shut(s|ting)? down|pivot\w*|ceo|cfo|cto|antitrust|openai|anthropic|nvidia|stripe|sequoia|a16z|\$\d+[bm]|billion|launch hn|acquihire|ftc|doj|lawsuit|sues|sued)\b/i;
  const NEWS_TABS = {
    week: { label: "Top this week", load: async () => (await alg("search", { tags: "story", numericFilters: `created_at_i>${now() - 7 * 86400},points>40`, hitsPerPage: 1000 }))
      .filter(h => STARTUP_RX.test(h.title)).sort((a, b) => b.points - a.points).slice(0, 60) },
    today: { label: "Last 24 hours", load: async () => (await alg("search_by_date", { tags: "story", numericFilters: `created_at_i>${now() - 86400},points>8`, hitsPerPage: 1000 }))
      .filter(h => STARTUP_RX.test(h.title)).sort((a, b) => b.points - a.points).slice(0, 60) },
    launches: { label: "YC launches", load: async () => (await alg("search_by_date", { query: "\"Launch HN\"", restrictSearchableAttributes: "title", tags: "story", hitsPerPage: 60 }))
      .filter(h => /^launch hn/i.test(h.title)) },
    show: { label: "Show HN", load: async () => (await alg("search", { tags: "show_hn", numericFilters: `created_at_i>${now() - 7 * 86400},points>20`, hitsPerPage: 60 })) },
  };
  const newsCache = {};
  const now = () => Math.floor(Date.now() / 1000);
  async function alg(path, p) {
    p.attributesToRetrieve = "title,url,points,num_comments,created_at_i,author"; p.attributesToHighlight = "";
    const r = await fetch(ALG + path + "?" + new URLSearchParams(p));
    if (!r.ok) throw new Error(r.status);
    return (await r.json()).hits.filter(h => h.title);
  }
  async function viewNews(params) {
    gridState = null;
    const tab = NEWS_TABS[params.get("tab")] ? params.get("tab") : "week";
    const week = SH.videos.filter(v => showOf(v)?.kind === "news" && !hidden.has(v.id) && v.u >= isoDaysAgo(7)).sort((a, b) => b.w - a.w);
    const picked = new Set(), shelf = week.filter(v => !picked.has(v.sh) && picked.add(v.sh));
    main.innerHTML = `<div class="head"><h2>Startup news</h2><span class="sub">Live from Hacker News: funding, launches, acquisitions, layoffs and the companies behind them</span></div>
      <div class="head"><h2>Latest from news shows</h2><span class="sub">TBPN, All-In, Bloomberg Tech, The Information and more</span><a class="chip" href="#/shows?kind=news">See all</a></div>
      <div class="grid shelf">${shelf.slice(0, 3).map((v, i) => card(v, i)).join("")}</div>
      <hr class="sep"><div class="head"><h2>On Hacker News</h2></div>
      <div class="chips ntabs">${Object.entries(NEWS_TABS).map(([k, t]) => `<a class="chip ${k === tab ? "on" : ""}" href="#/news?tab=${k}">${t.label}</a>`).join("")}</div>
      <ol class="nl" id="nl"><li class="sub">Loading…</li></ol>`;
    let hits;
    try { hits = await (newsCache[tab] ||= NEWS_TABS[tab].load().catch(e => { delete newsCache[tab]; throw e; })); }
    catch { if (location.hash.startsWith("#/news")) $("#nl").innerHTML = '<li class="sub">Could not reach Hacker News. Try again in a bit.</li>'; return; }
    if (!location.hash.startsWith("#/news") || !$("#nl")) return;
    $("#nl").innerHTML = hits.length ? hits.map(h => {
      const hn = `https://news.ycombinator.com/item?id=${h.objectID}`;
      let dom = ""; try { dom = h.url ? new URL(h.url).hostname.replace(/^www\./, "") : ""; } catch {}
      return `<li class="ni"><div class="pts">▲ ${h.points}</div><div style="min-width:0">
        <a class="tt" href="${esc(h.url || hn)}" target="_blank" rel="noopener">${esc(h.title)}</a>${dom ? ` <span class="dom">${esc(dom)}</span>` : ""}
        <div class="sm"><a href="${hn}" target="_blank" rel="noopener">${h.num_comments || 0} comments</a> · ${esc(h.author)} · ${ago(h.created_at_i)}</div></div></li>`;
    }).join("") : '<li class="sub">Nothing yet.</li>';
  }
  function viewTopic(t, params) {
    const key = params.get("sort") || "top";
    const list = sorted(DB.videos.filter(v => v.k === t && !hidden.has(v.id)), key);
    renderGrid({ title: t, sub: `${list.length.toLocaleString()} videos`, list, activeTopic: t, sort: { key, base: `#/t/${encodeURIComponent(t)}` } });
  }
  function viewForYou() {
    const n = history.length;
    renderGrid({
      title: "For You", sub: n ? `Tuned on the ${n} video${n === 1 ? "" : "s"} you've opened. Stays in this browser.` : "Open a few videos and this tunes itself to you. No account, nothing leaves your browser.",
      list: forYou(),
    });
  }
  function viewHistory() {
    const list = [...history].reverse().map(h => vid(h.id)).filter(Boolean);
    const uniq = [...new Map(list.map(v => [v.id, v])).values()];
    renderGrid({ title: "History", sub: uniq.length ? `<a href="#" id="clearH">Clear history</a>` : "", list: uniq, chips: false, emptyMsg: "Videos you open show up here." });
    const c = $("#clearH"); if (c) c.onclick = e => { e.preventDefault(); history = []; store.set("ft-history", history); route(); };
  }
  function viewSaved() {
    const list = [...saved].reverse().map(id => vid(id)).filter(Boolean);
    renderGrid({ title: "Watch later", list, chips: false, emptyMsg: "Hit Save on any video to keep it here." });
  }
  function viewChannel(name) {
    const list = DB.videos.filter(v => v.c === name).sort((a, b) => b.s - a.s);
    renderGrid({ title: name, sub: `${list.length} video${list.length === 1 ? "" : "s"} recommended on HN`, list, chips: false });
  }
  function viewSearch(q) {
    $("#q").value = q;
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    const pool = DB.videos.concat(SH.videos.filter(v => !byId.has(v.id)));
    const list = pool.map(v => {
      const hay = (v.t + " " + chName(v) + " " + (v.k || "")).toLowerCase();
      let sc = 0;
      for (const t of terms) { if (!hay.includes(t)) return null; sc += v.t.toLowerCase().includes(t) ? 2 : 1; }
      return [sc + (v.sh && !byId.has(v.id) ? Math.log1p(v.w || 0) * 0.15 : Math.log1p(v.s) * 0.5), v];
    }).filter(Boolean).sort((a, b) => b[0] - a[0]).map(x => x[1]);
    renderGrid({ title: `Results for “${q}”`, sub: `${list.length} videos`, list, chips: false, emptyMsg: "No matches. Try a company or founder name." });
  }
  function viewAbout() {
    gridState = null;
    main.innerHTML = `<div class="about">
      <h2>What is this?</h2>
      <p>FounderTube is YouTube without the algorithm, for people who care about startups and big tech. Every video here was recommended by real people on <a href="https://news.ycombinator.com" target="_blank" rel="noopener">Hacker News</a>: linked in a story or dropped in a comment as "you should watch this".</p>
      <p>How it was built: every HN story and comment since 2006 (from the open <code>open-index/hacker-news</code> archive) was scanned for YouTube links. Videos that at least two different people pointed to, or that hit the front page, were kept. Then Claude Sonnet read each one and kept only the startup, founder, VC, big tech, AI-company and business-of-tech videos, tagging each with a topic.</p>
      <p>Ranking is by how many distinct HN users recommended a video, plus the upvotes on stories that linked it. Thumbnails are the frame from the middle of the video, not the uploaded clickbait thumbnail. "For You" learns from what you open, entirely in your browser. No account, no tracking.</p>
      <p>Each video page shows the HN comments that recommended it, with links back to the threads.</p>
      <p><b>Founder interviews</b> are the full catalogs of ${SH.shows.filter(s => s.kind === "interviews").length} founder and investor shows (YC, Lenny's, 20VC, Acquired, Founders, Dwarkesh, No Priors, Stanford eCorner and more), full episodes only, no clips or shorts. <b>Startup news</b> pulls live from Hacker News (funding, YC launches, acquisitions, layoffs) next to the latest episodes of TBPN, All-In, Bloomberg Tech, The Information and other news shows.</p>
      <p>Data: <a href="data/videos.json">videos.json</a> (the whole index, take it and build your own).</p>
    </div>`;
  }

  async function viewWatch(id) {
    if (!byId.has(id) && shById.has(id)) return viewWatchShow(id);
    const v = byId.get(id);
    if (!v) { main.innerHTML = `<div class="empty">That video isn't in the index. <a href="https://www.youtube.com/watch?v=${esc(id)}">Open on YouTube</a></div>`; return; }
    gridState = null;
    history = history.filter(h => h.id !== id).concat({ id, at: Math.floor(Date.now() / 1000) }).slice(-500);
    store.set("ft-history", history);
    const rel = related(v);
    main.innerHTML = `<div class="watch">
      <div class="primary">
        <div class="player">${v.e ? `<iframe src="https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0&modestbranding=1" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen title="${esc(v.t)}"></iframe>`
          : `<div class="noembed"><div>This video can't be embedded.<br><br><a href="https://www.youtube.com/watch?v=${id}" target="_blank" rel="noopener">Watch it on YouTube</a></div></div>`}</div>
        <h1>${esc(v.t)}</h1>
        <div class="owner">${avatar(v.c)}<div><a class="name" href="#/c/${encodeURIComponent(v.c)}">${esc(v.c)}</a></div>
          <div class="acts">
            <button class="btn ${saved.has(id) ? "on" : ""}" id="saveBtn">${ic("save")}${saved.has(id) ? "Saved" : "Save"}</button>
            <a class="btn" href="https://www.youtube.com/watch?v=${id}" target="_blank" rel="noopener">${ic("yt")}YouTube</a>
            <button class="btn" id="hideBtn" title="Hide from Home and For You">${ic("x")}Not for me</button>
          </div></div>
        <div class="desc clip" id="desc"><b>${v.w ? fmtN(v.w) + " views · " : ""}${v.u || yr(v)} · <span class="hn">▲ ${v.p} HN recommender${v.p === 1 ? "" : "s"}</span> · <a href="#/t/${encodeURIComponent(v.k)}">${esc(v.k)}</a></b><span id="descTxt"></span></div>
        <div class="why" id="why"><h3>Why Hacker News recommends it</h3><div class="sub">Loading…</div></div>
      </div>
      <aside class="upnext"><h4>Up next</h4>${rel.map(r => `<div class="rv" data-id="${r.id}">
        <div class="thumb"><img loading="lazy" src="${thumb(r.id)}" onerror="this.onerror=null;this.src='https://i.ytimg.com/vi/${r.id}/hqdefault.jpg'" alt="">${r.d ? `<span class="dur">${fmtDur(r.d)}</span>` : ""}</div>
        <div><h3 class="t">${esc(r.t)}</h3><div class="ch">${esc(r.c)}</div><div class="st"><span class="hn">▲ ${r.p}</span> · ${yr(r)}</div></div></div>`).join("")}</aside>
    </div>`;
    window.scrollTo(0, 0);
    upNext = rel[0]?.id;
    $("#saveBtn").onclick = () => { saved.has(id) ? saved.delete(id) : saved.add(id); store.set("ft-saved", [...saved]); const b = $("#saveBtn"); b.classList.toggle("on"); b.innerHTML = ic("save") + (saved.has(id) ? "Saved" : "Save"); };
    $("#hideBtn").onclick = () => { hidden.add(id); store.set("ft-hidden", [...hidden]); $("#hideBtn").textContent = "Hidden"; };
    $("#desc").onclick = e => { if (e.target.closest("a")) return; $("#desc").classList.toggle("clip"); };
    const hn = await hnFor(id);
    if (location.hash !== `#/watch/${id}`) return;
    $("#descTxt").textContent = hn.desc ? "\n" + hn.desc : "";
    if (!hn.desc) $("#desc").classList.remove("clip");
    const stories = hn.stories.map(s => `<a class="story" href="https://news.ycombinator.com/item?id=${s.id}" target="_blank" rel="noopener">
      <div class="pts">▲ ${s.s}</div><div><div class="tt">${esc(s.t)}</div><div class="sm">${s.n} comments · by ${esc(s.by)} · ${ago(s.at)}</div></div></a>`).join("");
    const comments = hn.comments.map(c => `<div class="cm">${avatar(c.by)}<div style="min-width:0">
      <div class="by">${esc(c.by)}<span>${ago(c.at)}</span></div>
      <div class="x clip">${esc(c.x)}</div>
      <div class="lnk"><a href="https://news.ycombinator.com/item?id=${c.id}" target="_blank" rel="noopener">View on Hacker News ↗</a></div></div></div>`).join("");
    $("#why").innerHTML = `<h3>Why Hacker News recommends it</h3>
      <div class="sub">${v.p} people on HN pointed to this video${hn.stories.length ? `, and it was submitted as a story ${hn.stories.length === 1 ? "once" : hn.stories.length + " times"}` : ""}.</div>
      ${stories}${comments}`;
    main.querySelectorAll(".cm .x").forEach(x => x.onclick = () => x.classList.toggle("clip"));
  }
  function player(id, v) {
    return v.e !== 0 ? `<iframe src="https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0&modestbranding=1" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen title="${esc(v.t)}"></iframe>`
      : `<div class="noembed"><div>This video can't be embedded.<br><br><a href="https://www.youtube.com/watch?v=${id}" target="_blank" rel="noopener">Watch it on YouTube</a></div></div>`;
  }
  function rvCard(r) {
    const hv = byId.get(r.id), sh = r.sh ? showOf(r) : null;
    return `<div class="rv" data-id="${r.id}">
      <div class="thumb"><img loading="lazy" src="${thumb(r.id)}" onerror="this.onerror=null;this.src='https://i.ytimg.com/vi/${r.id}/hqdefault.jpg'" alt="">${r.d ? `<span class="dur">${fmtDur(r.d)}</span>` : ""}</div>
      <div><h3 class="t">${esc(r.t)}</h3><div class="ch">${esc(chName(r))}</div><div class="st">${sh ? `${hv ? `<span class="hn">▲ ${hv.p}</span> · ` : ""}${fmtN(r.w)} views · ${agoU(r.u)}` : `<span class="hn">▲ ${r.p}</span> · ${yr(r)}`}</div></div></div>`;
  }
  async function viewWatchShow(id) {
    const v = shById.get(id), sh = showOf(v);
    gridState = null;
    history = history.filter(h => h.id !== id).concat({ id, at: now() }).slice(-500);
    store.set("ft-history", history);
    const s = seen();
    const rel = SH.videos.filter(x => x.id !== id && !hidden.has(x.id) && (x.sh === v.sh || showOf(x)?.kind === sh.kind)).map(x => {
      let sc = Math.log1p(x.w) * 0.3 + (x.sh === v.sh ? 2 : 0) + (s.has(x.id) ? -3 : 0) + (crc32(x.id + id) % 100) / 60;
      return [sc, x];
    }).sort((a, b) => b[0] - a[0]).slice(0, 20).map(x => x[1]);
    main.innerHTML = `<div class="watch">
      <div class="primary">
        <div class="player">${player(id, v)}</div>
        <h1>${esc(v.t)}</h1>
        <div class="owner">${avatar(sh.n)}<div><a class="name" href="#/s/${v.sh}">${esc(sh.n)}</a><div class="subs">${esc(sh.b)}</div></div>
          <div class="acts">
            <button class="btn ${saved.has(id) ? "on" : ""}" id="saveBtn">${ic("save")}${saved.has(id) ? "Saved" : "Save"}</button>
            <a class="btn" href="https://www.youtube.com/watch?v=${id}" target="_blank" rel="noopener">${ic("yt")}YouTube</a>
            <button class="btn" id="hideBtn" title="Hide">${ic("x")}Not for me</button>
          </div></div>
        <div class="desc clip" id="desc"><b>${fmtN(v.w)} views · ${v.u} · <a href="#/s/${v.sh}">${esc(sh.n)}</a></b><span id="descTxt"></span></div>
        <div class="why"><h3>More from ${esc(sh.n)}</h3><div class="sub">${SH.videos.filter(x => x.sh === v.sh).length} episodes. <a href="#/s/${v.sh}?sort=views">Most watched</a> · <a href="#/s/${v.sh}">Latest</a></div></div>
      </div>
      <aside class="upnext"><h4>Up next</h4>${rel.map(rvCard).join("")}</aside>
    </div>`;
    window.scrollTo(0, 0);
    upNext = rel[0]?.id;
    $("#saveBtn").onclick = () => { saved.has(id) ? saved.delete(id) : saved.add(id); store.set("ft-saved", [...saved]); const b = $("#saveBtn"); b.classList.toggle("on"); b.innerHTML = ic("save") + (saved.has(id) ? "Saved" : "Save"); };
    $("#hideBtn").onclick = () => { hidden.add(id); store.set("ft-hidden", [...hidden]); $("#hideBtn").textContent = "Hidden"; };
    $("#desc").onclick = e => { if (e.target.closest("a")) return; $("#desc").classList.toggle("clip"); };
    const d = await showDesc(id);
    if (location.hash !== `#/watch/${id}`) return;
    $("#descTxt").textContent = d ? "\n" + d : "";
    if (!d) $("#desc").classList.remove("clip");
  }
  function related(v) {
    const s = seen();
    return DB.videos.filter(x => x.id !== v.id && !hidden.has(x.id)).map(x => {
      let sc = Math.log1p(x.s);
      if (x.c === v.c) sc += 2.5;
      if (x.k === v.k) sc += 2;
      if (s.has(x.id)) sc -= 3;
      sc += (crc32(x.id + v.id) % 100) / 100;
      return [sc, x];
    }).sort((a, b) => b[0] - a[0]).slice(0, 20).map(x => x[1]);
  }

  // ---------- sidebar ----------
  function renderSide(path) {
    const link = (href, icon, label, n = "") => `<a href="${href}" class="${path === href ? "on" : ""}">${ic(icon)}<span>${esc(label)}</span>${n !== "" ? `<span class="n">${n}</span>` : ""}</a>`;
    const showLinks = kind => SH.shows.filter(s => s.kind === kind).map(s => link(`#/s/${s.k}`, "dot", s.n, SH.videos.filter(v => v.sh === s.k).length)).join("");
    side.innerHTML = link("#/", "home", "Home") + link("#/foryou", "you", "For You") +
      link("#/shows", "mic", "Founder interviews") + link("#/news", "news", "Startup news") +
      link("#/?sort=recent", "fire", "Recently shared") + link("#/?sort=long", "clock", "Deep dives") +
      "<hr>" + link("#/history", "hist", "History") + link("#/saved", "save", "Watch later", saved.size || "") +
      (SH.shows.length ? `<hr><h4>Founder shows</h4>` + showLinks("interviews") + `<hr><h4>News shows</h4>` + showLinks("news") : "") +
      `<hr><h4>HN topics</h4>` + DB.topics.map(([t, n]) => link(`#/t/${encodeURIComponent(t)}`, "dot", t, n)).join("") +
      "<hr>" + link("#/about", "info", "About") +
      `<div class="foot">Every video was recommended by people on Hacker News. Inspired by <a href="https://karpathy.bearblog.dev/hacker-tube/" target="_blank" rel="noopener">HackerTube</a>.</div>`;
  }

  // ---------- router ----------
  let upNext = null, selected = -1;
  function route() {
    const h = location.hash.slice(1) || "/";
    const [path, qs] = h.split("?");
    const params = new URLSearchParams(qs || "");
    document.body.classList.remove("menu-open");
    renderSide("#" + h);
    const seg = path.split("/").filter(Boolean).map(decodeURIComponent);
    if (seg[0] === "watch" && seg[1]) viewWatch(seg[1]);
    else if (seg[0] === "t" && seg[1]) viewTopic(seg[1], params);
    else if (seg[0] === "c" && seg[1]) viewChannel(seg[1]);
    else if (seg[0] === "s" && seg[1]) viewShows(seg[1], params);
    else if (seg[0] === "shows") viewShows(null, params);
    else if (seg[0] === "news") viewNews(params);
    else if (seg[0] === "foryou") viewForYou();
    else if (seg[0] === "history") viewHistory();
    else if (seg[0] === "saved") viewSaved();
    else if (seg[0] === "about") viewAbout();
    else if (seg[0] === "search") viewSearch(params.get("q") || "");
    else viewHome(params);
    const t = seg[0] === "watch" ? vid(seg[1])?.t : seg[0] === "s" ? showByKey.get(seg[1])?.n : seg[1] ||
      ({ foryou: "For You", history: "History", saved: "Watch later", about: "About", search: params.get("q"), shows: "Founder interviews", news: "Startup news" }[seg[0]]);
    document.title = t ? `${t} · FounderTube` : "FounderTube";
    if (seg[0] !== "watch") window.scrollTo(0, 0);
  }

  main.addEventListener("click", e => {
    const c = e.target.closest(".vc,.rv");
    if (c && !e.target.closest("a")) location.hash = `#/watch/${c.dataset.id}`;
  });
  $("#searchForm").onsubmit = e => { e.preventDefault(); const q = $("#q").value.trim(); if (q) location.hash = `#/search?q=${encodeURIComponent(q)}`; $("#q").blur(); };
  $("#menu").onclick = () => document.body.classList.toggle(window.innerWidth <= 800 ? "menu-open" : "collapsed");
  const toggleTheme = () => {
    const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    const nxt = cur === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = nxt; try { localStorage.setItem("ft-theme", nxt); } catch {}
  };
  $("#theme").onclick = toggleTheme;
  const keys = $("#keys");
  $("#help").onclick = () => keys.hidden = false;
  $("#keysClose").onclick = () => keys.hidden = true;
  keys.onclick = e => { if (e.target === keys) keys.hidden = true; };

  function select(i) {
    const cards = main.querySelectorAll(".vc");
    if (!cards.length) return;
    selected = Math.max(0, Math.min(cards.length - 1, i));
    cards.forEach(c => c.classList.remove("sel"));
    const c = cards[selected]; c.classList.add("sel"); c.scrollIntoView({ block: "nearest", behavior: "smooth" });
    if (selected > cards.length - 6) moreCards();
  }
  let gPending = false;
  document.addEventListener("keydown", e => {
    if (e.target.matches("input,textarea") || e.metaKey || e.ctrlKey || e.altKey) { if (e.key === "Escape") e.target.blur(); return; }
    if (gPending) { gPending = false; if (e.key === "h") location.hash = "#/"; if (e.key === "f") location.hash = "#/foryou"; return; }
    if (e.key === "/") { e.preventDefault(); $("#q").focus(); $("#q").select(); }
    else if (e.key === "?") keys.hidden = !keys.hidden;
    else if (e.key === "Escape") { if (!keys.hidden) keys.hidden = true; else if (location.hash.startsWith("#/watch")) window.history.back(); }
    else if (e.key === "j") select(selected + 1);
    else if (e.key === "k") select(selected - 1);
    else if (e.key === "Enter" && selected >= 0) { const c = main.querySelectorAll(".vc")[selected]; if (c) location.hash = `#/watch/${c.dataset.id}`; }
    else if (e.key === "N" && upNext) location.hash = `#/watch/${upNext}`;
    else if (e.key === "t") toggleTheme();
    else if (e.key === "g") gPending = true;
  });

  Promise.all([
    fetch("data/videos.json").then(r => r.json()),
    fetch("data/shows.json").then(r => r.json()).catch(() => null),
  ]).then(([d, s]) => {
    DB = d; SHARDS = d.shards || 64;
    d.videos.forEach(v => byId.set(v.id, v));
    if (s) { SH = s; s.shows.forEach(x => showByKey.set(x.k, x)); s.videos.forEach(v => shById.set(v.id, v)); }
    window.addEventListener("hashchange", route);
    route();
  }).catch(() => { main.innerHTML = '<div class="empty">Could not load the video index.</div>'; });
})();
