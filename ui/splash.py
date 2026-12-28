"""Opening screen. It must stay the very first thing on the page, before the heavy imports.

It covers the page while the app is really loading. When the page is ready (theme.ready()), the
screen is cut down the middle like a sheet and slides open. Nothing here imports other parts.
"""
import streamlit as st

_HTML = """<style>
.sw-splash { position: fixed; inset: 0; z-index: 999990; display: grid; place-items: center; overflow: hidden;
  animation: sw-giveup .4s 15s both; }
.sw-splash .half { position: absolute; top: 0; bottom: 0; width: 50.1%; background: #17233B; }
.sw-splash .l { left: 0; } .sw-splash .r { right: 0; }
.sw-splash .cut { position: absolute; top: 0; bottom: 0; left: calc(50% - 1.5px); width: 3px; background: #FFC928; transform: scaleY(0); transform-origin: top; }
.sw-splash .mid { position: relative; width: min(78vw, 420px); color: #fff; font-family: Archivo, sans-serif; direction: ltr; }
.sw-splash .name { font-size: clamp(2.6rem, 9vw, 4rem); font-weight: 780; letter-spacing: -.02em; line-height: 1; font-variation-settings: "wdth" 112; }
.sw-splash .tape { margin-top: 1.5rem; height: 34px; width: 90%; border-right: 5px solid #fff; background-color: #FFC928;
  background-image: repeating-linear-gradient(90deg, #17233B 0 1.5px, transparent 1.5px 40px), repeating-linear-gradient(90deg, #17233B 0 1px, transparent 1px 10px);
  background-size: 100% 15px, 100% 8px; background-repeat: no-repeat; animation: sw-pull 1.3s cubic-bezier(.3, .7, .3, 1) both; }
.sw-splash .say { margin: 1rem 0 0; color: #C9D2E6; font-size: 1.05rem; }
@keyframes sw-pull { from { width: 0; } }
@keyframes sw-giveup { to { opacity: 0; visibility: hidden; } }
@keyframes sw-fade { to { opacity: 0; } }
@keyframes sw-cut { to { transform: scaleY(1); } }
@keyframes sw-l { to { transform: translateX(-101%); } }
@keyframes sw-r { to { transform: translateX(101%); } }
.stApp:has(.sw-ready) .sw-splash { animation: sw-giveup 0s 2.75s both; }
.stApp:has(.sw-ready) .sw-splash .mid { animation: sw-fade .25s 1.35s both; }
.stApp:has(.sw-ready) .sw-splash .cut { animation: sw-cut .4s 1.5s cubic-bezier(.6, 0, .4, 1) both, sw-fade .15s 1.95s forwards; }
.stApp:has(.sw-ready) .sw-splash .l { animation: sw-l .75s 1.95s cubic-bezier(.7, 0, .2, 1) both; }
.stApp:has(.sw-ready) .sw-splash .r { animation: sw-r .75s 1.95s cubic-bezier(.7, 0, .2, 1) both; }
@media (prefers-reduced-motion: reduce) {
  .sw-splash .tape { animation: none; }
  .stApp:has(.sw-ready) .sw-splash { animation: sw-giveup .2s .6s both; }
  .stApp:has(.sw-ready) .sw-splash :is(.mid, .cut, .l, .r) { animation: none; }
}
</style>
<div class="sw-splash" role="status" aria-label="SheetWise is opening"><div class="half l"></div><div class="half r"></div>
<div class="cut"></div><div class="mid"><div class="name">SheetWise</div><div class="tape"></div>
<p class="say">Measure. Plan. Cut.</p></div></div>"""


def splash() -> None:
    st.html(_HTML)
