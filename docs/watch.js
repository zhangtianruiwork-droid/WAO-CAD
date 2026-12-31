'use strict'

const film = document.getElementById('film')
const sound = document.getElementById('audio')
const problem = document.getElementById('problem')
const locales = document.querySelectorAll('[data-lang]')
const copy = [...document.querySelectorAll('[data-cn]')].map(el => [el, el.textContent])
const links = [...document.querySelectorAll('[data-cn-href]')].map(el => [el, el.getAttribute('href')])
const nav = document.querySelector('nav')
const source = {en: './media/wao-en.mp4', zh: './media/wao-zh.mp4'}
const poster = {en: './media/poster-en.jpg', zh: './media/poster-zh.jpg'}
let language
let resumeAt = 0

function updateSound() {
  const silent = film.muted || film.volume === 0
  const action = film.paused ? ['Play with sound', '有声播放']
    : silent ? ['Unmute', '开启声音'] : ['Mute', '静音']
  sound.querySelector('span').textContent = action[language === 'zh' ? 1 : 0]
  sound.querySelector('use').setAttribute('href', !film.paused && silent ? '#muted' : '#audible')
}

function play() {
  // Keep the native controls available if the browser needs another user gesture.
  film.play().catch(updateSound)
}

sound.addEventListener('click', () => {
  if (film.paused || film.muted || film.volume === 0) {
    film.muted = false
    if (film.volume === 0) film.volume = 1
    if (film.paused) play()
  } else {
    film.muted = true
  }
})
for (const event of ['play', 'pause', 'ended', 'volumechange']) {
  film.addEventListener(event, updateSound)
}
film.addEventListener('error', () => {
  problem.hidden = false
  sound.hidden = true
})
film.addEventListener('loadedmetadata', () => {
  if (resumeAt > 0 && resumeAt < film.duration) film.currentTime = resumeAt
  resumeAt = 0
})

function choose(lang) {
  if (language === lang) return
  const zh = lang === 'zh'
  const switching = Boolean(language)
  const playing = !film.paused && !film.ended
  if (switching && film.readyState >= 1) resumeAt = film.ended ? 0 : film.currentTime
  language = lang
  document.documentElement.lang = zh ? 'zh-CN' : 'en'
  for (const [el, en] of copy) el.textContent = zh ? el.dataset.cn : en
  for (const [el, en] of links) el.setAttribute('href', zh ? el.dataset.cnHref : en)
  for (const link of locales) link.setAttribute('aria-current', String(link.dataset.lang === lang))
  nav.setAttribute('aria-label', zh ? nav.dataset.cnLabel : 'Navigation')
  document.title = document.getElementById('title').textContent + ' · WAO CAD'
  problem.hidden = true
  sound.hidden = false
  if (switching || zh) {
    // Both cuts follow the same timeline. A paused switch should stay paused.
    const rate = film.playbackRate
    film.pause()
    film.poster = poster[lang]
    film.preload = resumeAt > 0 ? 'metadata' : 'none'
    film.src = source[lang]
    film.load()
    film.playbackRate = rate
    if (playing) play()
  }
  updateSound()
}

for (const link of locales) {
  link.addEventListener('click', event => {
    if (event.button || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return
    event.preventDefault()
    choose(link.dataset.lang)
    history.replaceState(null, '', link.href)
  })
}
choose(new URLSearchParams(location.search).get('lang') === 'zh' ? 'zh' : 'en')
