// Doc openclaw.json (JSON5) cua may dang co, chi xuat phan "khung" can de gop PhongBanAI.
// KHONG xuat token/key. Dung: node oc_skeleton.js <openclaw.json> <thu_muc_json5> <file_ra>
const fs = require('fs'), path = require('path');
const [cfgPath, json5Dir, outPath] = process.argv.slice(2);
const raw = fs.readFileSync(cfgPath, 'utf8').replace(/^\uFEFF/, '');
let strict = true, cfg;
try { cfg = JSON.parse(raw); } catch (e) { strict = false; cfg = require(json5Dir).parse(raw); }
const hasInclude = /"?\$include"?\s*:/.test(raw);
const tg = (cfg.channels || {}).telegram;
const agents = cfg.agents || {};
const sk = {
  strictJson: strict,
  hasInclude,
  agents: { entries: agents.entries || null, list: agents.list || null,
            ownership: agents.ownership || null,
            systemAgent: ((agents.defaults || {}).systemAgent || {}).agentId || null,
            defaultsModelsKeys: (agents.defaults && agents.defaults.models && typeof agents.defaults.models === 'object' && !Array.isArray(agents.defaults.models)) ? Object.keys(agents.defaults.models) : null },
  bindings: cfg.bindings || null,
  telegram: tg ? { exists: true, topLevelToken: !!(tg.botToken || tg.tokenFile), accounts: Object.keys(tg.accounts || {}), defaultAccount: tg.defaultAccount || null } : { exists: false },
  zalouserExists: !!((cfg.channels || {}).zalouser),
  providers: Object.keys(((cfg.models || {}).providers) || {}),
  gatewayPort: (cfg.gateway || {}).port || null
};
fs.writeFileSync(outPath, JSON.stringify(sk, null, 1), 'utf8');
