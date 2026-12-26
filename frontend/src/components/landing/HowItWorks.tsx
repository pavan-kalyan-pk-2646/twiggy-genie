const STEPS = [
  ['Say what you want', 'Browse the menus, or tell Genie.', <p key="a" className="ml-auto w-fit rounded-2xl rounded-br-md bg-violet px-4 py-2.5 text-lg">A burger, fries and a cold coffee under ₹500</p>],
  ['Choose what suits you', 'Your diet and allergies are always applied.', <ul key="b" className="flex flex-wrap gap-2">{['Cuisine', 'Diet', 'Price', 'Rating', 'Delivery time', 'Spice'].map((x) => <li key={x} className="rounded-full px-3.5 py-1.5 font-semibold ring-1 ring-line">{x}</li>)}</ul>],
  ['Confirm and follow it', 'See the full bill first, then every stage.', <ol key="c" className="space-y-1.5">{['Placed', 'Accepted', 'Being prepared', 'On the way', 'Delivered'].map((x) => <li key={x} className="flex items-center gap-3"><span className="size-2.5 rounded-full bg-gold" />{x}</li>)}</ol>],
] as const

export const HowItWorks = () => (
  <section id="how" className="brand scroll-mt-4 bg-midnight py-14 sm:py-20" aria-label="How it works">
    <ol className="mx-auto grid max-w-[88rem] gap-12 px-5 sm:px-10 lg:grid-cols-3">
      {STEPS.map(([title, text, example]) => <li key={title} className="flex flex-col border-t-2 border-gold pt-6"><h2 className="text-2xl">{title}</h2><p className="mt-2 text-lg text-oat">{text}</p><div className="mt-7 flex min-h-40 flex-1 flex-col justify-center rounded-xl bg-plum p-6">{example}</div></li>)}
    </ol>
  </section>
)
