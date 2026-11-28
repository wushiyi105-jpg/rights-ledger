"""产品配置：文案、字段、样例和主题只在这里改。"""

PRODUCT = {
  "name": "Rights Ledger",
  "scope": "local",
  "slug": "rights-ledger",
  "pkg": "rights_ledger",
  "cn": "权利台账",
  "kicker": "发布前逐项核验素材权利",
  "headline": "这张图能不能投这个渠道，证据在哪。",
  "deck": "素材、期限、渠道和署名逐项登记；按计划发布渠道核验，模糊条款留人工确认。",
  "action": "核验发布权利",
  "steps": [
    "登记素材与证据",
    "录入期限和渠道",
    "导出核验包"
  ],
  "fields": [
    {
      "name": "assets",
      "label": "素材（asset,kind,expiry,channels,credit,evidence）",
      "rows": 8
    },
    {
      "name": "plan",
      "label": "计划渠道（asset,channel）",
      "rows": 6
    }
  ],
  "sample": {
    "assets": "asset,kind,expiry,channels,credit,evidence\nA1,图片,2027-01-01,web;print,摄影/阿岚,LIC-1\nA2,视频,2026-10-01,web,剪辑/小何,LIC-2\nA3,字体,2028-01-01,web;print;social,字库A,LIC-3\nA4,音乐,2026-12-01,social,作曲/老周,\nA5,图片,2027-06-01,print,插画/阿青,LIC-5\nA6,图标,2027-11-01,web,icon set,LIC-6",
    "plan": "asset,channel\nA1,web\nA2,web\nA3,social\nA4,social\nA5,web\nA6,web"
  },
  "theme": {
    "bg": "#ecdfd7",
    "surface": "#fbf2eb",
    "ink": "#33231f",
    "muted": "#7b625b",
    "line": "#d9c1b5",
    "accent": "#8e2f35",
    "accent2": "#4b6152",
    "radius": "4px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "matrix"
}
