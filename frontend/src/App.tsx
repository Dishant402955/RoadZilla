import { MapPin, Route, ShieldCheck, Truck } from 'lucide-react'

function App() {
  return (
    <main className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-white/10">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-5">
          <a className="flex items-center gap-3 font-semibold tracking-tight" href="/">
            <span className="grid size-10 place-items-center rounded-xl bg-emerald-400 text-slate-950">
              <Route size={22} strokeWidth={2.5} />
            </span>
            <span className="text-xl">Road<span className="text-emerald-400">Zilla</span></span>
          </a>
          <span className="rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3 py-1 text-xs font-medium text-emerald-300">
            Frontend foundation
          </span>
        </div>
      </header>

      <section className="mx-auto grid max-w-7xl gap-12 px-6 py-20 lg:grid-cols-[1.1fr_0.9fr] lg:items-center">
        <div>
          <p className="mb-5 inline-flex items-center gap-2 text-sm font-medium text-emerald-300">
            <ShieldCheck size={16} /> Weather-aware route planning
          </p>
          <h1 className="max-w-2xl text-5xl font-semibold leading-[1.08] tracking-tight sm:text-6xl">
            Safer roads start with a <span className="text-emerald-400">smarter route.</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-8 text-slate-400">
            Compare routes by weather exposure, truck load, and travel time. The trip planner and live route analysis will be built here.
          </p>
          <div className="mt-9 flex flex-wrap gap-3">
            <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3 text-sm text-slate-300">
              <MapPin size={17} className="text-emerald-400" /> Route alternatives
            </div>
            <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3 text-sm text-slate-300">
              <Truck size={17} className="text-emerald-400" /> Load-aware risk
            </div>
          </div>
        </div>

        <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-slate-900 p-6 shadow-2xl shadow-black/30 sm:p-8">
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(52,211,153,0.12),transparent_55%)]" />
          <div className="relative">
            <div className="mb-8 flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-400">Trip workspace</p>
                <h2 className="mt-1 text-xl font-semibold">Ready to plan</h2>
              </div>
              <span className="size-2.5 rounded-full bg-emerald-400 shadow-[0_0_18px_rgba(52,211,153,0.6)]" />
            </div>
            <div className="space-y-4">
              <div className="rounded-2xl border border-white/10 bg-slate-950/70 p-4">
                <p className="text-xs font-medium uppercase tracking-wider text-slate-500">Origin</p>
                <p className="mt-2 text-slate-300">Enter pickup location</p>
              </div>
              <div className="rounded-2xl border border-white/10 bg-slate-950/70 p-4">
                <p className="text-xs font-medium uppercase tracking-wider text-slate-500">Destination</p>
                <p className="mt-2 text-slate-300">Enter delivery location</p>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="rounded-2xl border border-white/10 bg-slate-950/70 p-4">
                  <p className="text-xs font-medium uppercase tracking-wider text-slate-500">Load</p>
                  <p className="mt-2 text-slate-300">Weight (lb)</p>
                </div>
                <div className="rounded-2xl border border-white/10 bg-slate-950/70 p-4">
                  <p className="text-xs font-medium uppercase tracking-wider text-slate-500">Checkpoints</p>
                  <p className="mt-2 text-slate-300">25 miles</p>
                </div>
              </div>
              <div className="rounded-xl bg-emerald-400 px-4 py-3 text-center text-sm font-semibold text-slate-950">
                Trip planner coming in Phase 1
              </div>
            </div>
          </div>
        </div>
      </section>
      <footer className="border-t border-white/10 px-6 py-6 text-center text-xs text-slate-500">
        RoadZilla · Frontend scaffold · React + TypeScript + Vite
      </footer>
    </main>
  )
}

export default App
