/** A local vector print, shared between the sign-in page and matter directory. */
export function Landscape() {
  return (
    <svg
      className="landscape"
      aria-hidden="true"
      viewBox="0 0 760 560"
      fill="none"
    >
      <defs>
        <linearGradient id="sky" x2="0" y2="1">
          <stop stopColor="#a3d3bf" />
          <stop offset="1" stopColor="#fff1cd" />
        </linearGradient>
        <linearGradient id="sun" x2="0" y2="1">
          <stop stopColor="#ffb16c" />
          <stop offset="1" stopColor="#ffde98" />
        </linearGradient>
        <linearGradient id="water" x2="0" y2="1">
          <stop stopColor="#80b9a5" />
          <stop offset="1" stopColor="#25655e" />
        </linearGradient>
        <clipPath id="window">
          <path d="M106 540V301a274 274 0 0 1 548 0V540Z" />
        </clipPath>
        <pattern
          id="lines"
          width="5"
          height="5"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(32)"
        >
          <path
            d="M0 0v5"
            stroke="#0c453e"
            strokeOpacity=".35"
            strokeWidth="2"
          />
        </pattern>
        <g id="pine">
          <path
            d="M0 4C-32 6-17-133 0-173 14-147 30 3 0 4"
            fill="currentColor"
          />
          <path
            d="M0-148V15m0-105 8-24m-8 54-11-34M0-27l12-34"
            stroke="#e6d8a1"
            strokeOpacity=".44"
          />
        </g>
        <g id="column">
          <path fill="#ffe3ad" d="M-10 0h20v6H7v103h4v7h-22v-7h4V6h-3z" />
          <path
            fill="#b88452"
            d="M2 6h5v103H2zM-10 4h20v2h-20zm-1 109h22v3h-22z"
          />
          <path d="M-3 9v96M0 9v96" stroke="#d0995d" strokeWidth="1.5" />
        </g>
        <g id="shrub">
          <path
            d="M0 65C-36 56-50 24-33 16-53-10-7-17 0-39 20-11 51-15 36 14 65 39 22 62 0 65"
            fill="currentColor"
          />
          <path
            d="M0 92V-23M0 43l26-27M0 22-21-2M0 5l15-15M0 50l-28-24"
            stroke="#fae3a8"
            strokeOpacity=".4"
            strokeWidth="1.5"
          />
        </g>
      </defs>
      {[0, 1, 2].map((i) => (
        <path
          key={i}
          d={`M${96 - i * 9} 440V301a${284 + i * 9} ${284 + i * 9} 0 0 1 ${568 + 18 * i} 0v139`}
          stroke="#f3d294"
          strokeOpacity={0.62 - i * 0.18}
        />
      ))}
      <g clipPath="url(#window)">
        <path fill="url(#sky)" d="M0 0h760v520H0z" />
        <circle cx="460" cy="182" r="95" fill="url(#sun)" />
        {[0, 1, 2].map((i) => (
          <circle
            key={i}
            cx="460"
            cy="182"
            r={103 + i * 7}
            stroke="#fff3cd"
            opacity=".68"
          />
        ))}
        <path
          d="M81 166h169m-90 9h144m182 45h165M472 227h122M82 292h200"
          stroke="#fff9d8"
          strokeWidth="3"
        />
        <path
          d="M0 270Q112 190 220 260T470 270Q600 150 760 240V436H0"
          fill="#8cb8a0"
        />
        <path d="M0 238Q156 266 257 317T552 304T760 290V443H0" fill="#539183" />
        <path d="M0 288Q151 228 305 366T760 273V438H0" fill="#2f7569" />
        <path d="M0 288Q151 228 305 366T760 273V438H0" fill="url(#lines)" />
        {[0, 1, 2].map((i) => (
          <path
            key={i}
            transform={`translate(${240 + i * 32} ${121 - i * 9 + (i === 1 ? -13 : 0)}) scale(${1 - i * 0.18})`}
            d="M-16-6Q-6-7 0 2Q6-8 16-8"
            stroke="#23544c"
            strokeWidth="2.7"
            strokeLinecap="round"
          />
        ))}
        <g color="#15594d">
          {[167, 203, 553, 595].map((x, i) => (
            <use
              key={x}
              href="#pine"
              transform={`translate(${x} 402) scale(${i % 2 ? 0.76 : 1.06})`}
            />
          ))}
        </g>
        <path d="M160 334h440v98H160z" fill="#c28753" />
        <path d="M153 334h454v11H153z" fill="#f4cc8d" />
        {Array.from({ length: 15 }, (_, i) => (
          <path
            key={i}
            d={`M${173 + i * 28} 414v-42a9 9 0 0 1 18 0v42`}
            fill="#204e45"
          />
        ))}
        <path d="M251 289h258v125H251z" fill="#633f30" />
        <path
          d="M351 410v-69a29 29 0 0 1 58 0v69"
          fill="#123e38"
          stroke="#b8824b"
          strokeWidth="5"
        />
        <path d="M380 177v30" stroke="#76513c" strokeWidth="3" />
        <circle cx="380" cy="175" r="5" fill="#ffe1ab" />
        <path d="M311 258a69 69 0 0 1 138 0" fill="#f6c27d" />
        {[18, 38, 56, 67].map((r) => (
          <path
            key={r}
            d={`M${380 - r} 258a${r} 69 0 0 1 ${2 * r} 0`}
            stroke="#b27448"
            strokeWidth="2"
          />
        ))}
        <path d="M236 275l144-55 144 55v10H236z" fill="#ffe4b0" />
        <path d="M258 272l122-45 122 45Z" fill="#b67447" />
        <path d="M281 268l99-36 99 36Z" fill="#efb874" />
        <circle cx="380" cy="254" r="9" stroke="#ae6841" strokeWidth="3" />
        <path d="M245 285h270v13H245z" fill="#df9e60" />
        <path d="M245 290h270" stroke="#ffe4ae" strokeWidth="3" />
        {[263, 296, 329, 362, 398, 431, 464, 497].map((x) => (
          <use key={x} href="#column" x={x} y="297" />
        ))}
        {[0, 1, 2, 3].map((i) => (
          <path
            key={i}
            d={`M${242 - i * 11} ${414 + i * 6}h${276 + 22 * i}`}
            stroke="#f9d99b"
            strokeWidth="5"
          />
        ))}
        <path d="M0 438h760v130H0z" fill="url(#water)" />
        {Array.from({ length: 18 }, (_, i) => (
          <path
            key={i}
            d={`M${266 + i * 4 + 12 * Math.sin(i)} ${443 + i * 6}h${228 - i * 8}`}
            stroke="#ffdfa2"
            strokeWidth={i % 3 ? 2 : 4}
            strokeOpacity={0.8 - i * 0.037}
            strokeDasharray="32 8 14 2 57 4"
          />
        ))}
      </g>
      {[0, 1].map((i) => (
        <g key={i} transform={i ? "translate(760 0) scale(-1 1)" : undefined}>
          <use
            href="#pine"
            transform={`translate(111 434) scale(${i ? 1.53 : 1.27})`}
            color="#124e46"
          />
          <use
            href="#pine"
            transform="translate(60 440) scale(1.01)"
            color="#2d7563"
          />
          <use href="#shrub" transform="translate(165 370)" color="#448d72" />
          <use
            href="#shrub"
            transform="translate(213 410) scale(.66)"
            color="#1e604f"
          />
          <path d="M0 375Q98 437 242 424l44 19H0" fill="#0b3c37" />
          <path d="M0 404Q59 478 254 475L314 490H0" fill="#19564d" />
          <use
            href="#shrub"
            transform="translate(82 421) scale(1.26)"
            color="#29715e"
          />
          <use href="#shrub" transform="translate(30 446)" color="#103e39" />
          <path d="M0 432Q110 479 189 475L345 526H0" fill="#103e39" />
          <path d="M0 458L340 536H0" fill="url(#lines)" />
        </g>
      ))}
      <path d="M0 479Q203 470 313 523Q528 485 760 491V560H0" fill="#0b3733" />
    </svg>
  );
}
