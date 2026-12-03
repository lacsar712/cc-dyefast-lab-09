/* 色牢度染厂台 · cards */
(function () {
  const sealedHost = () => document.getElementById("sealed-table");
  const lightsHost = () => document.getElementById("warehouse-lights");
  const outHost = () => document.getElementById("warehouse-out");

  async function refreshSealed() {
    const host = sealedHost();
    if (!host) return;
    try {
      const data = await DF.api("GET", "/api/cards/sealed");
      DF.renderTable(host, data.items || [], ["card_no", "lot_no", "grade_no", "rank", "status", "note"]);
    } catch (ex) {
      host.textContent = String(ex.message || ex);
    }
  }

  async function refreshLights() {
    const host = lightsHost();
    if (!host) return;
    try {
      const data = await DF.api("GET", "/api/dye/warehouse");
      const rows = (data.lights || []).map((x) => {
        const tone = x.sealable ? "st-ok" : "st-bad";
        const light = x.sealable ? "可封" : "拒封";
        return `<tr><td>${DF.esc(x.lot_no)}</td><td class="${tone}">${light}</td>` +
          `<td>${DF.esc(x.rank || "-")}</td><td>${DF.esc(x.reason || "—")}</td></tr>`;
      });
      host.innerHTML = rows.length
        ? `<table class="data"><thead><tr><th>坯布批号</th><th>齐套灯</th><th>色差档</th><th>拒因</th></tr></thead><tbody>${rows.join("")}</tbody></table>`
        : "<p class='muted'>暂无批次</p>";
    } catch (ex) {
      host.textContent = String(ex.message || ex);
    }
  }

  async function lookupView() {
    const lot = document.getElementById("warehouse-lot")?.value?.trim();
    const out = outHost();
    if (!out) return;
    if (!lot) { DF.flash("请填写坯布批号", true); return; }
    try {
      const data = await DF.api("GET", `/api/dye/warehouse?lot=${encodeURIComponent(lot)}`);
      out.textContent = JSON.stringify(data.view || data, null, 2);
    } catch (ex) {
      DF.flash(String(ex.message || ex), true);
    }
  }

  DF.bindPage({
    active: 'cards',
    apiBase: '/api/cards',
    preferredKeys: ['id', 'card_no', 'lot_no', 'grade_no', 'status', 'note'],
    formMap: {

    },
    onReady() {
      document.getElementById("btn-warehouse")?.addEventListener("click", lookupView);
      refreshSealed();
      refreshLights();
    },
  });
})();
