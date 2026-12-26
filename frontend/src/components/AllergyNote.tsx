import { TriangleAlert } from 'lucide-react'

/** The one warning that must not be missed. Dark text on solid gold, so it stands out and reads clearly on every background of the site. */
export function AllergyNote({ children, className = '' }: { children: string; className?: string }) {
  if (!children) return null
  return (
    <div role="note" className={`flex items-start gap-3.5 rounded-2xl bg-[#f5b52e] p-4 text-[#17120f] sm:p-5 ${className}`}>
      <TriangleAlert className="mt-0.5 size-8 shrink-0" strokeWidth={2.4} aria-hidden="true" />
      <div className="min-w-0"><p className="text-2xl font-extrabold leading-tight">Allergy warning</p><p className="mt-1 max-w-[60ch] text-xl font-semibold leading-snug">{children}</p></div>
    </div>
  )
}

/** Takes the server's own allergy warning out of a reply, so it can be drawn as a warning and not as one more line of chat. */
export const splitWarning = (text: string): [string, string] => {
  if (/^Allergy to [^:\n]+: this cannot be checked/.test(text)) return ['', text]
  const [said = '', ...note] = text.split(/\n*\*\*Please note:\*\* (?=Restaurants here don't list )/)
  return [said, note.join(' ')]
}
