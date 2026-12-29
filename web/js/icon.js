// 图标：全部自己画的，24 格，两层：一层淡色块托底（竖线前面），一层线条（竖线后面）。鼠标移上去线条会重新描一遍。
(function (G) {
'use strict';
const I = {
  // 导航和通用
  play: 'M8 5.2v13.600L18.800 12z|M8 5.200v13.600L18.800 12z',
  battle: 'M12 3c1 4 5.500 6 5.500 11a5.500 5.500 0 0 1-11 0c0-2 .9-3.400 2-4.500.3 1.600 1 2.300 1.900 2.300C11 9 10.500 6 12 3z|M12 3c1 4 5.500 6 5.500 11a5.500 5.500 0 0 1-11 0c0-2 .9-3.400 2-4.500.3 1.600 1 2.300 1.900 2.300C11 9 10.500 6 12 3zM12 19.500c-1.500 0-2.400-1-2.400-2.300 0-1.500 1.400-2 2.400-3.400 1 1.400 2.400 1.900 2.400 3.400 0 1.300-.9 2.300-2.400 2.300z',
  book: 'M12 6.500C9.500 4.800 6.500 4.600 3.500 5.300v12.900c3-.7 6-.5 8.500 1.300z|M12 6.500C9.500 4.800 6.500 4.600 3.500 5.300v12.900c3-.7 6-.5 8.500 1.300 2.500-1.800 5.500-2 8.500-1.300V5.300c-3-.7-6-.5-8.500 1.200zM12 6.500v13M15 9.500c1-.3 2-.4 3-.3M15 13c1-.3 2-.4 3-.3',
  clock: 'M12 12V3.500a8.500 8.500 0 0 1 8.500 8.500z|M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM12 7.500V12l3.200 2.200',
  cup: 'M7.500 4h9v6a4.500 4.500 0 0 1-9 0z|M7.500 4h9v6a4.500 4.500 0 0 1-9 0zM7.500 6H4.200c0 3 1.300 4.700 3.700 5M16.500 6h3.300c0 3-1.300 4.700-3.700 5M12 14.500V18M8.300 20.500c0-1.600 1.400-2.500 3.700-2.500s3.700.9 3.700 2.500z',
  star: 'M12 3.500l2.600 5.400 5.900.8-4.300 4.100 1 5.900L12 16.900l-5.200 2.800 1-5.900L3.500 9.700l5.900-.8z|M12 3.500l2.600 5.400 5.900.8-4.300 4.100 1 5.900L12 16.900l-5.200 2.800 1-5.900L3.500 9.700l5.900-.8z',
  about: 'M12 3a9 9 0 100 18 9 9 0 000-18z|M12 3a9 9 0 100 18 9 9 0 000-18zM12 11v5.500M12 7.500v.200', guide: 'M12 5L2.500 9.500 12 14l9.500-4.500z|M12 5L2.500 9.500 12 14l9.500-4.500zM6.500 11.500v4.700c1.500 1.500 3.300 2.300 5.500 2.300s4-.8 5.500-2.300v-4.700M21.500 9.500v5',
  bot: 'M5 8.500h14v10.500H5z|M7 8.500h10a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-6.500a2 2 0 0 1 2-2zM12 8.500V5.200M12 5.200a1.100 1.100 0 1 0 0-2.200 1.100 1.100 0 0 0 0 2.200zM9 12v1.800M15 12v1.800M10 16.300h4M2.700 12.500v3M21.300 12.500v3',
  swap: 'M4 6.500h12v4H4zM8 13.500h12v4H8z|M4 8.500h14.500M15 5l3.500 3.500L15 12M20 15.500H5.500M9 12l-3.500 3.500L9 19',
  list: 'M4 4.500h16v4H4z|M9.500 6.500H20M9.500 12H20M9.500 17.500H20M4 6.500l1.200 1.200L7.300 5.500M4 12l1.200 1.200L7.300 11M4.700 17.500h1.500',
  bars: 'M5 8.500h5v7H5zM14 6.500h5v8h-5z|M7.500 4v4.500M7.500 15.500V20M5 8.500h5v7H5zM16.500 3v3.500M16.500 14.500V19M14 6.500h5v8h-5z',
  trend: 'M3.500 17l5.500-5.500 4 3 7.500-8V20h-17z|M3.500 17L9 11.500l4 3 7.500-8M15.500 6h5v5',
  ball: 'M12 3a7.500 7.500 0 1 0 0 15 7.500 7.500 0 0 0 0-15z|M12 3a7.500 7.500 0 1 0 0 15 7.500 7.500 0 0 0 0-15zM7 21h10M8.500 18l-1 3M15.500 18l1 3M8.300 12.500l2.400-2.700 2 1.700 3-3.600',
  sunrise: 'M6.500 16a5.500 5.500 0 0 1 11 0z|M6.500 16a5.500 5.500 0 0 1 11 0M2.500 16h19M6 19.500h12M12 7V3.500M10 5.300l2-2 2 2M5 9.500l1.300 1.300M19 9.500l-1.300 1.300',
  gavel: 'M9.200 5.200l5.600 5.600-3.600 3.600-5.600-5.600z|M9.200 5.200l5.600 5.600-3.600 3.600-5.600-5.600zM8.200 4.200l7.600 7.600M4.600 7.800l7.600 7.600M13 12.600l7 7M4 20h8',
  wind: 'M3 8.500h11a2.700 2.700 0 1 0-2.700-2.700zM3 12.500h15a2.700 2.700 0 1 1-2.700 2.700z|M3 8.500h11a2.700 2.700 0 1 0-2.700-2.700M3 12.500h15.300a2.700 2.700 0 1 1-2.700 2.700M3 16.500h7.500a2.200 2.200 0 1 1-2.200 2.200',
  radar: 'M12 12L6 6a8.500 8.500 0 0 1 12 0z|M12 3.500a8.500 8.500 0 1 0 8.500 8.500M12 8a4 4 0 1 0 4 4M12 12l6.500-6.500M12 12h.1M18.500 8.500h.1',
  crown: 'M4 8l4 3.500L12 5l4 6.500L20 8l-1.500 9h-13z|M4 8l4 3.500L12 5l4 6.500L20 8l-1.500 9h-13zM5.500 20h13M12 13.500h.1',
  pen: 'M5 19l1-4.300L15.700 5l3.300 3.300L9.300 18z|M5 19l1-4.300L15.700 5a1.600 1.600 0 0 1 2.300 0l1 1a1.600 1.600 0 0 1 0 2.300L9.300 18zM13.700 7l3.300 3.300M13 20h7',
  note: 'M6 3.500h8.500L19 8v12.500H6z|M6 3.500h8.500L19 8v12.500H6zM14.500 3.500V8H19M9 12.500l1.800 1.800 3.700-3.800M9 17.500h6',
  cal: 'M4.500 5.500h15V10h-15z|M4.500 5.500h15v15h-15zM4.500 10h15M8.500 3v4M15.500 3v4M9 15.300l2 2 4-4',
  diary: 'M5 5.500A2 2 0 0 1 7 3.500h2v17H7a2 2 0 0 1-2-2z|M7 3.500h12v17H7a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2zM9 3.500v17M12 8.500h4M12 12h4',
  gear: 'M12 8.500a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7z|M12 8.700a3.300 3.300 0 1 0 0 6.600 3.300 3.300 0 0 0 0-6.600zM10.300 3.500h3.400l.5 2.500 1.700 1 2.400-.9 1.700 3-1.900 1.700v2.400l1.900 1.700-1.700 3-2.400-.9-1.700 1-.5 2.500h-3.400l-.5-2.500-1.700-1-2.400.9-1.700-3 1.900-1.700v-2.400L4 9.100l1.700-3 2.400.9 1.700-1z',
  grid: 'M4 4h7v7H4zM13 13h7v7h-7z|M5.500 4H9.500A1.500 1.500 0 0 1 11 5.500v4A1.500 1.500 0 0 1 9.500 11h-4A1.500 1.500 0 0 1 4 9.500v-4A1.500 1.500 0 0 1 5.500 4zM14.500 4h4A1.500 1.500 0 0 1 20 5.500v4a1.500 1.500 0 0 1-1.500 1.500h-4A1.500 1.500 0 0 1 13 9.500v-4A1.500 1.500 0 0 1 14.500 4zM5.500 13h4a1.500 1.500 0 0 1 1.500 1.500v4A1.500 1.500 0 0 1 9.500 20h-4A1.500 1.500 0 0 1 4 18.500v-4A1.500 1.500 0 0 1 5.500 13zM14.500 13h4a1.500 1.500 0 0 1 1.500 1.500v4a1.500 1.500 0 0 1-1.500 1.500h-4a1.500 1.500 0 0 1-1.500-1.500v-4a1.500 1.500 0 0 1 1.500-1.500z',
  swords: 'M4 4h3.500l9 9-3.500 3.500-9-9z|M4 4h3.500l9.500 9.500-3.500 3.500L4 7.500zM20 4h-3.500l-4 4M7.500 13L7 13.500l3.500 3.500.5-.5M12.500 18.500l6-6M16 15.500l4.500 4.500M11.500 18.500l-6-6M8 15.500L3.500 20',
  // 训练
  target: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z|M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM12 2.500v5M12 16.500v5M2.500 12h5M16.500 12h5M12 12h.1',
  mask: 'M3 8.500c3-1.500 6-1.500 9 0 3-1.500 6-1.500 9 0 .5 5-1.500 8-4.500 8-2 0-3-2-4.500-2s-2.500 2-4.500 2c-3 0-5-3-4.500-8z|M3 8.500c3-1.500 6-1.500 9 0 3-1.500 6-1.500 9 0 .5 5-1.500 8-4.500 8-2 0-3-2-4.500-2s-2.500 2-4.500 2c-3 0-5-3-4.500-8zM6.500 11.700c1-.9 2.200-.9 3.200 0M14.300 11.700c1-.9 2.200-.9 3.200 0',
  dice: 'M12 3l8 4.500L12 12 4 7.500z|M12 3l8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9M12 7.500h.1M7 12.500h.1M9 16.700h.1M16 14.500h.1',
  limit: 'M4 3.500h16V7H4z|M4 5h16M12 20.500V9M7.500 13.500L12 9l4.500 4.500',
  one: 'M6 4h12l-3 4.500 3 4.500H6z|M6 21V4M6 4h12l-3 4.500 3 4.500H6M10 7.200l1.300-.9v4.700',
  stairs: 'M3.500 20.500v-4H8v-4h4.500v-4H17v-4h3.500v16z|M3.500 20.500v-4H8v-4h4.500v-4H17v-4h3.500M3.500 20.500h17v-16',
  up2: 'M3.500 18L10 11.500l3 3 7.500-8.500V20.500h-17z|M3.500 18L10 11.500l3 3L20.500 6M15.500 5.500h5v5',
  dn2: 'M3.500 6l6.500 6.500 3-3 7.500 8.500v2.500h-17z|M3.500 6l6.500 6.500 3-3 7.500 8.500M15.500 18.500h5v-5',
  floor: 'M4 17h16v3.500H4z|M4 19h16M12 3.500V15M7.500 10.500L12 15l4.500-4.500',
  slide: 'M3.500 3.500v4H8v4h4.500v4H17v4h3.500v-16z|M3.500 3.500v4H8v4h4.500v4H17v5M14 17.700l3 3 3-3',
  vol: 'M4 14h3.500v6.500H4zM10.300 11h3.500v9.500h-3.500zM16.500 15h3.500v5.500h-3.500z|M4 14.500h3.500v6H4zM10.300 12h3.500v8.500h-3.500zM16.500 15.500H20v5h-3.500zM4 9.500l5-4 4 2.500 7-5',
  pulse: 'M3 4.500h18v15H3z|M3 12.500h4l2.300-6 4 11.500 2.700-7.500 1.300 2H21M3 21h18',
  flame: 'M12 3c1 4 5.500 6 5.500 11a5.500 5.500 0 0 1-11 0c0-2 .9-3.400 2-4.500.3 1.600 1 2.300 1.900 2.300C11 9 10.500 6 12 3z|M12 3c1 4 5.500 6 5.500 11a5.500 5.500 0 0 1-11 0c0-2 .9-3.400 2-4.500.3 1.600 1 2.300 1.900 2.300C11 9 10.500 6 12 3zM4 21h16',
  engulf: 'M12 4.500h7.500v14H12z|M7 6.500V9M7 14v2.500M4.500 9h5v5h-5zM15.700 2.500v2M15.700 18.500v3M12 4.500h7.500v14H12z',
  magnet: 'M5 4h4.500v4.500H5zM14.500 4H19v4.500h-4.500z|M5 4h4.500v8a2.500 2.500 0 0 0 5 0V4H19v8a7 7 0 0 1-14 0zM5 8.500h4.500M14.500 8.500H19M12 21.500h.1M7 20.700l-.7 1M17 20.700l.7 1',
  turn: 'M3.500 6c4 0 4 11 8.500 11s4-12 8.500-12v15.500h-17z|M3.500 6c4 0 4 11 8.500 11s4-11.500 8-11.500M16.500 3l4 2.500-3 3.500',
  sprint: 'M12 7a7 7 0 1 0 0 14 7 7 0 0 0 0-14z|M12 7a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM9.500 3h5M12 3v4M18 6.500l1.500 1.500M12.800 10.500l-2.300 3.500h3l-2.300 3.500',
  board: 'M4 3.500h16v6H4z|M4 3.500h16v6H4zM8 6.500h8M12 21v-8M8.500 16l3.500-3.500 3.500 3.500',
  two: 'M4 12.500h7v8H4zM13 4h7v16.500h-7z|M4 12.500h7v8H4zM13 4h7v16.500h-7zM6.500 15.300l1-.7v3.700M15.300 9.300c.2-1.900 2.600-1.700 2.400.1-.1 1-1.500 1.800-2.400 3h2.500M4.500 8.500L9 4M5.700 4H9v3.300',
  rebound: 'M3.500 4L10 18l3-5 7.500-9v16.500h-17z|M3.500 4L10 18l3-5 7-8.500M15.200 4h5v5M4 21h16',
  crack: 'M4 4h16v6H4z|M4 4h6l1.500 2.500L9.500 8l2 2H4zM14 4h6v6h-5l-1.500-2 2-1.500zM12 12.500v8M8.500 17l3.500 3.500 3.500-3.500',
  loop: 'M20 12a8 8 0 0 1-15 4l4-1z|M4 12a8 8 0 0 1 14-5.300M20 12a8 8 0 0 1-14 5.300M18.500 3v4h-4M5.500 21v-4h4M12 9v6M10 11h4v2.500h-4z',
  breakout: 'M3.500 10h17v10.500h-17z|M3 10h4.500M10 10h2M17 10h4M4 18.500l4.500-4 3 2L19 4.500M14 4h5v5',
  dip: 'M3 9c5 0 6 8 10 8 3.500 0 4-3 8-4v7.500H3z|M3 11c5 0 6 8 10 8 3.500 0 4-3 8-4M10 4v2M10 12v2.500M7.800 6h4.400v6H7.800zM17 11V4.500M14.700 6.800L17 4.500l2.300 2.300',
  seed: 'M4 17h3v3.500H4zM9 18h3v2.500H9zM14 8h5v12.500h-5z|M4 17.500h3v3H4zM9 18.500h3v2H9zM14 9h5v11.500h-5zM5 8.500c0 3 1.500 5 4.500 5M7.200 11.500l2.500 2-2.500 2.200M16.500 6.500V3',
  anchor: 'M4 13a8 8 0 0 0 16 0l-3 1a5 5 0 0 1-10 0z|M12 7.500V21M12 7.500a2.200 2.200 0 1 0 0-4.400 2.200 2.200 0 0 0 0 4.400zM8.500 11h7M4 13.500c.3 4.500 3.500 7.500 8 7.500s7.700-3 8-7.500M2.800 15.300L4 13.500l1.900 1M21.200 15.300L20 13.500l-1.900 1',
  peak: 'M2.500 19.500L9 7l3.500 6L15 9.500l6.500 10z|M2.500 19.500L9 7l3.500 6L15 9.500l6.500 10zM7 10.800l2 1.500 2-1.500M17.500 2.500v4.500M15.500 5l2 2 2-2',
  box: 'M3 7h13v10H3z|M3 7h14M3 17h14M3.500 14l3-4.500 3 5 3-5 2.500 3.500M17 12h4M19 10l2 2-2 2',
  sprout: 'M12 12C12 7.500 9 5 4 5c0 5 3 7.500 8 7zM12 14c0-4 3-6 8-6 0 4.500-3 6.500-8 6z|M12 20.500V12M12 12C12 7.500 9 5 4 5c0 5 3 7.500 8 7zM12 14.500c0-4 3-6 8-6 0 4.500-3 6.500-8 6zM7 20.500h10',
  tee: 'M4 5h7v14H4z|M7.500 19V5M4 8.500L7.500 5 11 8.500M16.500 5v14M13 15.500l3.500 3.500 3.500-3.500',
  comet: 'M14 4c3-1 5-1 6 0s1 3 0 6l-6.500 6.500-6-6z|M14 4c3-1 5-1 6 0s1 3 0 6l-6.500 6.500-6-6zM15.500 8.500h.1M8.500 9.500L5 10.500l-1.500 3 3.500.3M14.500 15.500l-1 3.500-3 1.500-.3-3.500M6.500 17.500L3.500 20.500',
  index: 'M4 9.500L12 4l8 5.500z|M4 9.500L12 4l8 5.500zM6 9.500v8M10 9.500v8M14 9.500v8M18 9.500v8M3.500 20h17M4.500 17.500h15',
  barrel: 'M6 9h12v7H6z|M6.500 3.500h11M6.500 20.500h11M7 3.500c-1.300 5.500-1.300 11.500 0 17M17 3.500c1.300 5.500 1.300 11.500 0 17M6 9h12M6 15.500h12',
  city: 'M9.500 3.500h6v17h-6z|M9.500 20.500v-17h6v17M4 20.500V11h5.500M15.500 8H20v12.500M2.500 20.500h19M12.500 7h.1M12.500 10.500h.1M12.500 14h.1M6.800 14.500h.1M17.800 11.500h.1M17.800 15h.1',
  globe: 'M12 3.500c-4.700 4.700-4.700 12.300 0 17 4.700-4.700 4.700-12.300 0-17z|M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM3.500 12h17M12 3.500c-4.700 4.700-4.700 12.300 0 17 4.700-4.700 4.700-12.300 0-17z',
  bond: 'M3.500 6h11v12h-11z|M3.500 6h17v4a2 2 0 0 0 0 4v4h-17v-4a2 2 0 0 0 0-4zM14.500 6v2M14.500 11v2M14.500 16v2M7.500 10h4M7.500 14h4',
  pie: 'M14 3.500a6.500 6.500 0 0 1 6.500 6.500H14z|M11 6v7h7a7 7 0 1 1-7-7zM14 3.500a6.500 6.500 0 0 1 6.500 6.500H14z',
  // 工具条
  layers: 'M12 3.500l8.500 4.500L12 12.500 3.500 8z|M12 3.500l8.500 4.500L12 12.500 3.500 8zM3.500 12l8.500 4.500 8.500-4.500M3.500 16l8.500 4.500 8.500-4.500',
  ind: 'M3.500 4h17v16h-17z|M3.500 15c3 0 3.500-8 7-8s3 7 5.500 7 2.500-3 4.500-4M3.500 20h17M5.500 9h.1M18.500 6h.1',
  lay: 'M3.500 4.500h8v15h-8z|M5 4.500h14a1.500 1.500 0 0 1 1.500 1.500v12a1.500 1.500 0 0 1-1.500 1.500H5A1.500 1.500 0 0 1 3.500 18V6A1.500 1.500 0 0 1 5 4.500zM11.500 4.500v15M11.500 12h9',
  peaks: 'M4 6h5v2.500H4zM4 10.500h14V13H4zM4 15h9v2.500H4z|M4 3.500v17M4 6h5M4 9h9.500M4 12h16M4 15h10.500M4 18h5.500',
  wave: 'M3 13.500c3-9 5.500 7 9 .5s4.500-7 9-4V20H3z|M3 13.500c3-9 5.500 7 9 .5s4.500-7 9-4M3 20h18',
  last: 'M6 6l7 6-7 6z|M6 6l7 6-7 6M18 5v14',
  full: 'M4 4h6L4 10zM20 20h-6l6-6z|M4 9.500V4h5.500M14.500 4H20v5.500M20 14.500V20h-5.500M9.500 20H4v-5.500M4 4l5 5M20 20l-5-5',
  redo: 'M12 8v8l5-4z|M19.500 12A7.500 7.500 0 1 1 17 6.400M17.500 2.500v4.300h-4.300',
  down: '|M7 10l5 5 5-5', go: '|M10 7l5 5-5 5', left: '|M14 7l-5 5 5 5', x: '|M6.500 6.500l11 11M17.500 6.500l-11 11',
  empty: 'M4 13h4.500l1.500 2.500h4L15.500 13H20v6.500H4z|M4 13l2.500-8h11l2.500 8v6.500H4zM4 13h4.500l1.500 2.500h4l1.500-2.500H20M10 9h4'
};
const Q = G.GQ;
Q.ic = (k, c) => { const [f, s] = (I[k] || I.grid).split('|'); return '<svg class="ic' + (c ? ' ' + c : '') + '" viewBox="0 0 24 24" aria-hidden="true">' + (f ? '<path class="tone" d="' + f + '"/>' : '') + '<path pathLength="1" d="' + s + '"/></svg>'; };
Q.icons = I;
// 每种训练自己的图案
Q.icE = { spec: 'target', blind: 'mask', random: 'dice', naked: 'bars', zt: 'limit', first: 'one', lian: 'stairs', up: 'up2', dn: 'dn2', dt: 'floor', ldt: 'slide', vp: 'vol', fs: 'pulse', hot: 'flame', fanbao: 'engulf', qiang: 'magnet', rzq: 'turn', dragon: 'crown', ultra: 'sprint', daban: 'board', erban: 'two', fanhe: 'rebound', zhaban: 'crack', hui: 'loop', tupo: 'breakout', cai: 'dip', di: 'seed', chaodi: 'anchor', gao: 'peak', heng: 'box', xin: 'sprout', zuot: 'tee', yao: 'comet', index: 'index', fut: 'barrel', hk: 'city', us: 'globe', cb: 'bond', etf: 'pie' };

// ---- 动效 ----
// 选中块滑过去：分段按钮、标签、侧栏换选项时，底色从旧位置滑到新位置
const sel = '.seg,.chips[data-ch],.tabs,.sn,#nav', on = b => b && [...b.querySelectorAll('.on:not(.sw)')].find(x => x.closest(sel) === b && x.getClientRects().length), slide = (box, r0, find) => { const box2 = box.isConnected ? box : find(), n = on(box2); if (!n || Q.calm()) return; const r = n.getBoundingClientRect(); if (!r.width || !r0.width || Math.abs(r.x - r0.x) + Math.abs(r.y - r0.y) < 2) return; const z = +getComputedStyle(document.body).zoom || 1, s = n.style; n.classList.remove('slid'); s.setProperty('--dx', (r0.x - r.x) / z + 'px'); s.setProperty('--dy', (r0.y - r.y) / z + 'px'); s.setProperty('--sx', r0.width / r.width); void n.offsetWidth; n.classList.add('slid'); setTimeout(() => { n.classList.remove('slid'); for (const k of ['--dx', '--dy', '--sx']) s.removeProperty(k); }, 380); };
addEventListener('click', e => { const b = e.target.closest && e.target.closest('button,a'), box = b && b.closest(sel), o = on(box); if (!o || o === b || !box.contains(b)) return; const r = o.getBoundingClientRect(), k = box.dataset, q = box.id ? '#' + box.id : k.seg ? '.seg[data-seg="' + k.seg + '"]' : k.ch ? '.chips[data-ch="' + k.ch + '"]' : box.classList.contains('tabs') ? '.tabs' : '.sn'; let n = 0; const go = () => { const c = box.isConnected ? box : document.querySelector(q), t = on(c); if (t && t !== o) slide(c, r, () => c); else if (n++ < 12) setTimeout(go, 25); }; setTimeout(go, 0); }, true);
// 点按的水波，从手指落点散开
addEventListener('pointerdown', e => { const b = e.target.closest && e.target.closest('.btn.p,.act,.pgo,.qm,.hub button,.qk button,.mode,.bk button'); if (!b || b.disabled || Q.calm() || e.button) return; const r = b.getBoundingClientRect(), z = +getComputedStyle(document.body).zoom || 1, d = Math.hypot(r.width, r.height) * 2 / z, i = document.createElement('span'), w = document.createElement('span'); w.className = 'rpw'; i.className = 'rp'; i.style.cssText = 'width:' + d + 'px;height:' + d + 'px;left:' + ((e.clientX - r.left) / z - d / 2) + 'px;top:' + ((e.clientY - r.top) / z - d / 2) + 'px'; w.append(i); b.append(w); setTimeout(() => w.remove(), 520); }, true);
// 换主题：新颜色从点的地方一圈圈铺开
Q.reveal = (e, fn) => { if (!document.startViewTransition || Q.calm() || document.hidden) return fn(); const x = e.clientX || innerWidth / 2, y = e.clientY || innerHeight / 2, R = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y)), t = document.startViewTransition(fn); t.ready.then(() => document.documentElement.animate({ clipPath: ['circle(0 at ' + x + 'px ' + y + 'px)', 'circle(' + R + 'px at ' + x + 'px ' + y + 'px)'] }, { duration: 420, easing: 'cubic-bezier(.3,.7,.2,1)', pseudoElement: '::view-transition-new(root)' })).catch(() => { }); };
// 程序文件改过就自动换新：样式直接替换；脚本改了，等下次切换页面时重新打开。安卓包里的文件不会变，不用查
if (!/Android/.test(navigator.userAgent)) {
  const hash = t => { let h = t.length; for (let i = 0; i < t.length; i++) h = h * 31 + t.charCodeAt(i) | 0; return h; };
  let base, last = 0, stale = false, busy = false;
  const look = async () => { const o = {}; await Promise.all(['./', ...[...document.querySelectorAll('script[src],link[rel=stylesheet]')].map(x => (x.src || x.href).split('?')[0])].map(async u => { const r = await fetch(u, { cache: 'no-store' }); if (!r.ok) throw 0; o[u] = hash(await r.text()); })); return o; };
  const check = async nav => {
    if (stale && nav && !document.querySelector('.dlg')) return location.reload();
    if (busy || document.hidden || Date.now() - last < 8000) return; busy = true; last = Date.now();
    try {
      const o = await look(); if (!base) { base = o; return; }
      const d = Object.keys(o).filter(u => o[u] !== base[u]); if (!d.length) return; base = o;
      if (d.every(u => /\.css$/.test(u))) { const a = document.querySelector('link[rel=stylesheet]'), n = a.cloneNode(); n.href = d[0] + '?' + Date.now(); n.onload = () => a.remove(); n.onerror = () => n.remove(); a.after(n); }
      else { stale = true; if (nav && !document.querySelector('.dlg')) location.reload(); }
    } catch (e) { } finally { busy = false; }
  };
  addEventListener('load', () => setTimeout(() => check(), 1500)); addEventListener('hashchange', () => check(true)); addEventListener('focus', () => check()); document.addEventListener('visibilitychange', () => check());
}
})(window);
