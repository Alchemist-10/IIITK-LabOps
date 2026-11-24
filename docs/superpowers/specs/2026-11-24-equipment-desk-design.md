# LabOps equipment desk

## Purpose

Make LabOps feel like a useful college equipment desk. The main screen should answer what needs attention, what equipment is ready, and how to submit a request. The chosen direction is warm, practical, and compact, with orange accents.

## Visual language

- Warm paper background, near-black graphite text, pale neutral surfaces, and a dark orange primary action with accessible white text.
- Thin rules, small corner radii, restrained shadows, and clear typography. Use local system fonts, including a monospace face for unit IDs and operational labels.
- A compact light navigation rail with a simple LabOps wordmark and numbered navigation. The selected lab remains visible in the header.
- Remove the decorative gradient hero, floating icon tiles, oversized empty equipment illustrations, and generic motivational copy.
- Keep equipment icons small and functional. Do not invent equipment photos or imply the synthetic fixtures are real institutional assets.

## Main workspace

1. A header identifies the selected lab, the signed-in role, and the live/offline state.
2. A concise title, “Equipment desk,” sits beside the orange “Request equipment” action.
3. A slim operational summary shows ready units, requests awaiting review, active loans, and source documents. Counts come from the existing API.
4. A prominent request queue lists actual requests with date, requester, and status. Managers see pending reviews first; students see their recent requests.
5. A compact equipment register shows unit ID, model, category, condition, and a request action. A short guidance section links to the evidence library.

## Other screens

- Equipment uses compact rows instead of large decorative cards. Preserve search, category filters, and maintenance controls.
- Requests keeps status filters and clear row actions. Request detail retains exact citations, verification issues, replanning history, and staff decisions.
- Evidence uses readable source rows with document versions and expandable content. Preserve upload and replacement behavior.
- Insights remains a technical screen with measured model usage and trace details, styled consistently.
- Login uses a concise equipment-desk introduction and a clear sign-in form with existing demo identities.
- Onboarding and membership screens retain their working forms and authorization boundaries.

## Interaction and accessibility

Retain existing API contracts, escaping, keyboard controls, focus indicators, and dialog semantics. At mobile widths, navigation collapses behind the existing menu, summary counts wrap, and equipment rows adapt without horizontal page overflow. Statuses use text as well as color. Loading and error messages explain the current action plainly.

## Scope and verification

This is a presentation change to the existing buildless HTML/CSS/JavaScript application. Live Gemini activation and reindexing are a separate task and can proceed independently. Verify desktop and mobile layouts, student request creation, manager review, equipment filters, source expansion, and browser errors. Run JavaScript syntax and relevant backend checks if fixes affect backend code. Do not claim live AI success based solely on the health endpoint.
