// Clean informational placeholder for modules scheduled in upcoming phases.

import { Link } from "react-router-dom";
import { ArrowLeft, Layers } from "lucide-react";
import Layout from "../components/Layout";

interface PlaceholderPageProps {
  title: string;
  phase: string;
  description: string;
  plannedFeatures: string[];
}

export default function PlaceholderPage({
  title,
  phase,
  description,
  plannedFeatures,
}: PlaceholderPageProps) {
  return (
    <Layout title={title} subtitle={`Scheduled for ${phase}`}>
      <div className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex items-start gap-4">
          <div className="rounded-xl bg-teal-50 p-3 text-teal-700">
            <Layers className="h-6 w-6" />
          </div>
          <div className="max-w-2xl">
            <span className="inline-flex items-center rounded-full bg-navy-900/10 px-3 py-1 text-xs font-semibold text-navy-900">
              {phase}
            </span>
            <h2 className="mt-3 text-lg font-semibold text-navy-900">{title} Module</h2>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{description}</p>

            <ul className="mt-4 grid gap-2 text-sm text-slate-700 sm:grid-cols-2">
              {plannedFeatures.map((feature) => (
                <li key={feature} className="flex items-center gap-2">
                  <span className="h-1.5 w-1.5 rounded-full bg-teal-600" />
                  <span>{feature}</span>
                </li>
              ))}
            </ul>

            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                to="/"
                className="inline-flex items-center gap-2 rounded-lg bg-navy-900 px-4 py-2 text-sm font-medium text-white hover:bg-navy-800"
              >
                <ArrowLeft className="h-4 w-4" />
                Back to Dashboard
              </Link>
              <Link
                to="/registration"
                className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Open Patient Registration
              </Link>
            </div>
          </div>
        </div>
      </div>
    </Layout>
  );
}
