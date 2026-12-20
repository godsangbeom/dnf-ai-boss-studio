const icons:Record<string,string>={
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 chart:'M3 3v18h18 M8 16v-4m5 4V5m5 11V9',
 layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
 magic:'M10 3Q10 11 2 12Q10 12 10 21Q11 12 19 12Q10 11 10 3Z M18 2v6m-3-3h6M19 16v5m-2-2h4',
 shield:'M12 2l9 4q0 13-9 16Q3 19 3 6z M8 12l3 3 5-6',
 time:'M2 4h20M2 10h9m4 0h5M6 16h13M3 21h8M14 2v20',
 logs:'M3 6l6 6-6 6m9 0h9',
 target:'M12 2v5m0 10v5M2 12h5m10 0h5M4 12a8 8 0 1 0 16 0 8 8 0 1 0-16 0M11 12h2',
 path:'M4 15v-3q0-4 4-4h9M4 15a3 3 0 1 0 .01 0M17 5l4 3-4 3',
}
export function Icon({name}:{name:string}){
 return <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]}/></svg>
}
