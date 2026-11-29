# Scrim stops from Podsauce apps/web/src/styles/scrim-gradient.ts.
# Keep this reference card in sync if SCRIM_COORDINATES changes.
__scrim_print() {
  local accent='' dim='' reset=''

  if [ -t 1 ] && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-}" != dumb ]; then
    accent="$(printf '\033[1;36m')"
    dim="$(printf '\033[2m')"
    reset="$(printf '\033[0m')"
  fi

  printf '\n%sSCRIM GRADIENT%s  %sPodsauce stop reference%s\n' "$accent" "$reset" "$dim" "$reset"
  printf '%s\n' 'A smooth fade from the supplied color to transparent.'
  printf '\n%s%-9s %-10s %-11s %s%s\n' "$accent" 'Position' 'Next gap' 'Strength' 'Fade' "$reset"
  printf '%s\n' '-----------------------------------------------------'

  while IFS='|' read -r position gap strength fade; do
    printf '%-9s %-10s %-11s %s\n' "$position" "$gap" "$strength" "$fade"
  done <<'STOPS'
0%|19%|100%|####################
19%|15%|73.8%|###############-----
34%|13%|54.1%|###########---------
47%|9.5%|38.2%|########------------
56.5%|8.5%|27.8%|######--------------
65%|8%|19.4%|####----------------
73%|7.2%|12.6%|###-----------------
80.2%|5.9%|7.5%|##------------------
86.1%|4.9%|4.2%|#-------------------
91%|4.2%|2.1%|#-------------------
95.2%|3%|0.8%|--------------------
98.2%|1.8%|0.2%|--------------------
100%|-|0%|--------------------
STOPS

  printf '\n%sHow to use it%s\n' "$accent" "$reset"
  printf '%s\n' \
    '  - Positions are measured along the gradient, from its colored start.' \
    '    The smaller gaps near 100% shape a soft, nearly invisible tail.' \
    '  - Strength multiplies the input color alpha: 73.8% of rgba(..., .1)' \
    '    contributes about .0738 alpha at the 19% stop.' \
    '  - Put the scrim above an image or base color. Aim the colored end at' \
    '    text or a focal edge; reverse the direction for the opposite edge.' \
    '  - To confine the fade, multiply every stop position by the band size.' \
    '    For a 40% band, the 19% stop lands at 7.6% of the element.' \
    '  - Check text contrast against the underlying image and at responsive' \
    '    sizes. The scrim helps readability but does not guarantee contrast.'

  printf '\n%sCSS example%s  %s(full-width fade; change color and direction)%s\n' "$accent" "$reset" "$dim" "$reset"
  cat <<'CSS'
  .hero {
    --scrim-color: rgba(0, 0, 0, .7);
    background-image:
      linear-gradient(to right,
        var(--scrim-color) 0%,
        color-mix(in srgb, var(--scrim-color) 73.8%, transparent) 19%,
        color-mix(in srgb, var(--scrim-color) 54.1%, transparent) 34%,
        color-mix(in srgb, var(--scrim-color) 38.2%, transparent) 47%,
        color-mix(in srgb, var(--scrim-color) 27.8%, transparent) 56.5%,
        color-mix(in srgb, var(--scrim-color) 19.4%, transparent) 65%,
        color-mix(in srgb, var(--scrim-color) 12.6%, transparent) 73%,
        color-mix(in srgb, var(--scrim-color) 7.5%, transparent) 80.2%,
        color-mix(in srgb, var(--scrim-color) 4.2%, transparent) 86.1%,
        color-mix(in srgb, var(--scrim-color) 2.1%, transparent) 91%,
        color-mix(in srgb, var(--scrim-color) 0.8%, transparent) 95.2%,
        color-mix(in srgb, var(--scrim-color) 0.2%, transparent) 98.2%,
        transparent 100%),
      url('/hero.jpg');
    background-size: cover;
  }
CSS
  printf '\n'
}

scrim() {
  __scrim_print || return

  if __scrim_print | /usr/bin/pbcopy; then
    local highlight='' reset=''
    if [ -t 1 ] && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-}" != dumb ]; then
      highlight="$(printf '\033[1;42;30m')"
      reset="$(printf '\033[0m')"
    fi
    printf '\n  %s COPIED TO CLIPBOARD %s  Scrim table, guidance, and CSS example\n\n' "$highlight" "$reset"
  else
    printf '\n  scrim: could not copy to clipboard\n' >&2
    return 1
  fi
}
