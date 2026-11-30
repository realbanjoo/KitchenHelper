# UX review of the current frontend (Phase 1)

Reviewed on 2026-11-30 by running the app and screenshotting the real pages at phone width
(390 px) and desktop width (1280 px): sign-in (with an error), households, household detail,
invite link, join page, password change, 404, the admin site. Screenshots are in `docs/ux-review/`.

## Verdict

The pages work and are readable, but they look unfinished: one green bar, system font, white cards,
and a few unstyled controls. Nothing has a point of view yet, and the most important buttons
(removing people, leaving) look the worst. Most of the cost to fix is small.

## Problems, worst first

### 1. Danger buttons are unstyled and fail contrast (high)
![household on a phone](ux-review/household-phone.png)
"Remove from household" and "Leave this household" keep the browser's default button look: grey
bevelled border, black text on dark red (contrast 2.97:1; WCAG AA needs 4.5:1, white on the same
red is 7.07:1), small tap area (under 44 px high), and no confirmation before a destructive
action. `.danger` and `.secondary` only set colours; there is no shared base `button` style.

### 2. The invite link is awkward on a phone (high)
![invite link on a phone](ux-review/invite-phone.png)
This is the main way people join, and it is a long monospace string to select by hand. There is no
Copy button and no Share button (the browser's share sheet would open WhatsApp or Messages
directly). The "will not be shown again" warning is plain text, so it is easy to miss. The card also
has an empty-looking gap at the top.

### 3. The sign-in error is wrong and cold (medium)
![sign-in error](ux-review/login-error-phone.png)
Django's default wording says "both fields may be case-sensitive", but the email is not
case-sensitive here, which is confusing. The error is plain red text with no icon and no
`role="alert"`, so screen readers may not announce it. There is no show-password toggle, which
matters on a phone keyboard.

### 4. The header is crowded on a phone and misaligned on desktop (medium)
Phone: the brand sits on one line and four items wrap to a second line (Households, Sign out, EN,
FR), with "Sign out" next to the page link as if it were navigation. "EN FR" are cryptic codes.
Desktop: the brand sits at the far left edge while the content is a centred 40 rem column, so the
left edges do not line up.
![household on desktop](ux-review/household-desktop.png)

### 4b. Whole rows are not tappable (medium)
On the households list only the name is a link, so the tap target is a small strip of text inside
a big card. The whole card should open the household.

### 5. No visual identity (medium)
System font, one green, white cards with identical radius and padding, no logo, no illustration in
empty states, no dark mode. The heading hierarchy is flat on a phone (an h1 only a little bigger than
body text). It reads as a template.

### 6. The admin site looks like a different product (low)
![admin on a phone](ux-review/admin-phone.png)
Stock Django blue and yellow, upper-case headers. Acceptable for an admin tool, but a few lines of
CSS in the brand colours would make it feel like part of the app.

### 7. Smaller accessibility gaps (low)
- No skip-to-content link.
- Flash messages have no `role="status"`, so they are not announced.
- The language buttons rely on `title` only; they should say "Français" / "English" to a screen
  reader (`lang` attribute on each).
- Focus rings are the browser default (fine) but not designed; the first input shows a heavy black
  ring.

### What is already good
Semantic landmarks (`header`, `nav`, `main`), one `h1` per page, labelled form fields, 44 px minimum
for primary buttons and inputs, mobile-first layout with no horizontal scrolling, translated
strings, white-on-green header contrast 5.04:1, and useful page titles.

## Recommendations

### Quick wins (about an afternoon, no redesign)
1. One shared `button` base style (size 44 px, radius, padding, focus ring) with `primary`,
   `secondary` and `danger` variants that all pass contrast (white text on the danger red).
2. A confirmation step for removing a member and leaving a household (a small page or a
   `<dialog>`; works without JavaScript on the confirmation page).
3. Invite link: Copy button, Share button (`navigator.share`, hidden if unsupported), a clear
   expiry line ("valid for 24 hours, one use"), and a bordered, selectable link box.
4. Sign-in: custom error text ("Email or password is not right."), `role="alert"`, show-password
   toggle.
5. Make the whole household card a link; add `role="status"` to messages; skip link; language
   buttons with real names.
6. Header: brand and menu on one row on a phone; Sign out and language moved into the menu or a
   compact account menu; align the header's inner width with the content column on desktop.

### Next step: give it an identity (before Phase 2 screens are built)
- Pick a direction that suits a kitchen: warm and friendly (cream paper background, deep green
  plus a tomato accent for actions and warnings, rounded corners, a friendly display font for
  headings with a plain body font). Self-host the fonts (no third-party requests).
- Put colours, spacing, radius and type scale in CSS variables so Phase 2 screens reuse them.
- Real empty states ("No households yet" with a short illustration and one clear button).
- Dark mode through `prefers-color-scheme`, using the same variables.
- Brand the admin site with the same palette.

### Plan the navigation for the coming features
Inventory, Recipes, Meal plan and Groceries will be the main places. On a phone use a bottom tab
bar with those four, and a household switcher at the top (people can belong to several
households). Doing this before Phase 2 avoids rebuilding the header twice.

## How to verify changes
Take the same screenshots again at 320, 390, 768 and 1280 px, check contrast with an automated
tool, and tab through every page by keyboard. A Playwright check that screenshots the key pages
would keep this from regressing.
