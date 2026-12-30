// Searchable department-grouped multi-select laboratory test picker + selected tests table.

import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Check, ChevronDown, Search, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { TestItem } from "../types";

const DEPARTMENT_ORDER = [
  "HAEMATOLOGY",
  "BIOCHEMISTRY",
  "SEROLOGY / IMMUNOLOGY",
  "ENDOCRINOLOGY",
  "CLINICAL PATHOLOGY / MICROBIOLOGY",
  "OTHER",
];

interface TestMultiSelectProps {
  selectedTests: TestItem[];
  onChange: (tests: TestItem[]) => void;
}

export default function TestMultiSelect({
  selectedTests,
  onChange,
}: TestMultiSelectProps) {
  const [tests, setTests] = useState<TestItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [deptFilter, setDeptFilter] = useState("ALL");
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setLoading(true);
    api
      .listTests({ active_only: true })
      .then(setTests)
      .catch(() => setTests([]))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const onOutsideClick = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutsideClick);
    return () => document.removeEventListener("mousedown", onOutsideClick);
  }, []);

  const selectedIds = useMemo(
    () => new Set(selectedTests.map((t) => t.id)),
    [selectedTests]
  );

  const groupedTests = useMemo(() => {
    const q = search.trim().toLowerCase();
    const filtered = tests.filter((t) => {
      const dept = (t.department || "OTHER").toUpperCase();
      if (deptFilter !== "ALL" && dept !== deptFilter) return false;
      if (!q) return true;
      return (
        t.name.toLowerCase().includes(q) ||
        t.code.toLowerCase().includes(q) ||
        dept.toLowerCase().includes(q)
      );
    });

    const groups = new Map<string, TestItem[]>();
    for (const dept of DEPARTMENT_ORDER) {
      groups.set(dept, []);
    }
    for (const t of filtered) {
      const dept = DEPARTMENT_ORDER.includes((t.department || "").toUpperCase())
        ? t.department.toUpperCase()
        : "OTHER";
      const list = groups.get(dept) ?? [];
      list.push(t);
      groups.set(dept, list);
    }

    return Array.from(groups.entries()).filter(([, items]) => items.length > 0);
  }, [tests, search, deptFilter]);

  const toggleTest = (test: TestItem) => {
    if (selectedIds.has(test.id)) {
      return; // Prevent duplicate selection inside the dropdown
    }
    onChange([...selectedTests, test]);
  };

  const removeTest = (testId: number) => {
    onChange(selectedTests.filter((t) => t.id !== testId));
  };

  const totalAmount = useMemo(
    () => selectedTests.reduce((sum, item) => sum + Number(item.price || 0), 0),
    [selectedTests]
  );

  return (
    <div className="space-y-4">
      <div ref={containerRef} className="relative">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          className="flex w-full items-center justify-between rounded-md border border-slate-300 bg-white px-3 py-2 text-left text-sm text-slate-900 hover:border-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
        >
          <span>
            {selectedTests.length === 0 ? (
              <span className="text-slate-500">
                Search and select laboratory tests (e.g., CBC, FBS, Widal, TSH, Urine R/M)...
              </span>
            ) : (
              <span className="font-semibold text-navy-900">
                {selectedTests.length} test{selectedTests.length === 1 ? "" : "s"} selected · Total{" "}
                INR {totalAmount.toFixed(2)}
              </span>
            )}
          </span>
          <ChevronDown className="ml-2 h-4 w-4 shrink-0 text-slate-500" />
        </button>

        {open && (
          <div className="absolute z-40 mt-1 w-full rounded-lg border border-slate-300 bg-white shadow-xl">
            <div className="space-y-2 border-b border-slate-200 p-2.5">
              <div className="flex flex-col gap-2 sm:flex-row">
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    type="text"
                    autoFocus
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search by test name or code (CBC, WIDAL, LFT)..."
                    className="w-full rounded-md border border-slate-300 py-1.5 pl-8 pr-3 text-sm focus:border-teal-600 focus:outline-none"
                  />
                </div>
                <select
                  value={deptFilter}
                  onChange={(e) => setDeptFilter(e.target.value)}
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
                >
                  <option value="ALL">All Departments</option>
                  {DEPARTMENT_ORDER.map((dept) => (
                    <option key={dept} value={dept}>
                      {dept}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="max-h-72 overflow-y-auto">
              {loading ? (
                <div className="p-4 text-xs text-slate-500">Loading test catalogue...</div>
              ) : groupedTests.length === 0 ? (
                <div className="p-4 text-xs text-slate-500">
                  No active tests matched "{search.trim()}".{" "}
                  <Link to="/tests" className="font-semibold text-teal-700 underline">
                    Manage or add tests in Test Management
                  </Link>
                </div>
              ) : (
                groupedTests.map(([department, items]) => (
                  <div key={department}>
                    <div className="sticky top-0 border-y border-slate-200 bg-slate-100 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-navy-900">
                      {department}
                    </div>
                    {items.map((test) => {
                      const alreadySelected = selectedIds.has(test.id);
                      return (
                        <button
                          key={test.id}
                          type="button"
                          disabled={alreadySelected}
                          onClick={() => toggleTest(test)}
                          className={`flex w-full items-center justify-between border-b border-slate-100 px-3 py-2 text-left text-sm ${
                            alreadySelected
                              ? "cursor-not-allowed bg-teal-50/70 text-teal-900"
                              : "hover:bg-slate-50"
                          }`}
                        >
                          <div className="min-w-0 pr-3">
                            <span className="font-medium text-slate-900">{test.name}</span>
                            <span className="ml-2 font-mono text-xs text-slate-500">
                              [{test.code}]
                            </span>
                          </div>
                          <div className="flex shrink-0 items-center gap-3">
                            <span className="text-xs font-semibold text-slate-700">
                              INR {Number(test.price || 0).toFixed(2)}
                            </span>
                            {alreadySelected && (
                              <span className="inline-flex items-center gap-1 rounded bg-teal-100 px-1.5 py-0.5 text-[11px] font-semibold text-teal-800">
                                <Check className="h-3 w-3" />
                                Added
                              </span>
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                ))
              )}
            </div>

            <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
              <span>Need an unlisted test? Add it under "Other" in Test Management.</span>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-100"
              >
                Done
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Selected Tests Table */}
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
            <tr>
              <th className="px-3.5 py-2.5">Test Name</th>
              <th className="px-3.5 py-2.5">Department</th>
              <th className="px-3.5 py-2.5">Test Code</th>
              <th className="px-3.5 py-2.5 text-right">Price</th>
              <th className="px-3.5 py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {selectedTests.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-3.5 py-5 text-center text-xs text-slate-500">
                  No tests selected yet. Choose one or more tests from the dropdown above.
                </td>
              </tr>
            ) : (
              selectedTests.map((test) => (
                <tr key={test.id} className="hover:bg-slate-50">
                  <td className="px-3.5 py-2 font-medium text-slate-900">{test.name}</td>
                  <td className="px-3.5 py-2 text-xs text-slate-600">{test.department}</td>
                  <td className="px-3.5 py-2 font-mono text-xs font-semibold text-navy-900">
                    {test.code}
                  </td>
                  <td className="px-3.5 py-2 text-right font-medium text-slate-800">
                    INR {Number(test.price || 0).toFixed(2)}
                  </td>
                  <td className="px-3.5 py-2 text-right">
                    <button
                      type="button"
                      onClick={() => removeTest(test.id)}
                      className="inline-flex items-center gap-1 rounded border border-red-200 px-2 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Remove
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
          {selectedTests.length > 0 && (
            <tfoot className="border-t border-slate-200 bg-slate-50 text-xs font-bold text-navy-900">
              <tr>
                <td colSpan={2} className="px-3.5 py-2.5">
                  Total Selected Tests: {selectedTests.length}
                </td>
                <td className="px-3.5 py-2.5 text-right">Total Charges</td>
                <td className="px-3.5 py-2.5 text-right text-sm">
                  INR {totalAmount.toFixed(2)}
                </td>
                <td />
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </div>
  );
}
