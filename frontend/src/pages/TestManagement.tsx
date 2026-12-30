// Centralized Test Catalogue, Parameter Templates & Lab-Configured Biological Reference Intervals.

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import type { ResultType, TestDetail, TestItem, TestParameter } from "../types";

const DEPARTMENTS = [
  "HAEMATOLOGY",
  "BIOCHEMISTRY",
  "SEROLOGY / IMMUNOLOGY",
  "ENDOCRINOLOGY",
  "CLINICAL PATHOLOGY / MICROBIOLOGY",
  "OTHER",
];

export default function TestManagement() {
  const { user } = useAuth();
  const isAdmin = user?.role === "administrator";
  const [searchParams, setSearchParams] = useSearchParams();

  const [query, setQuery] = useState("");
  const [department, setDepartment] = useState(
    () => searchParams.get("department") ?? "ALL"
  );
  const [tests, setTests] = useState<TestItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  // Add / Edit Test Modal
  const [showCreate, setShowCreate] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [newDept, setNewDept] = useState("BIOCHEMISTRY");
  const [newPrice, setNewPrice] = useState("0");
  const [newSpecimen, setNewSpecimen] = useState("Serum");
  const [editingTest, setEditingTest] = useState<TestItem | null>(null);

  // Parameter & Reference Interval Config Modal
  const [activeTest, setActiveTest] = useState<TestDetail | null>(null);
  const [paramCode, setParamCode] = useState("");
  const [paramName, setParamName] = useState("");
  const [paramUnit, setParamUnit] = useState("");
  const [paramType, setParamType] = useState<ResultType>("numerical");
  const [paramGroup, setParamGroup] = useState("");

  const [intervalTarget, setIntervalTarget] = useState<TestParameter | null>(null);
  const [intGender, setIntGender] = useState<"Any" | "Male" | "Female">("Any");
  const [intAgeMin, setIntAgeMin] = useState("");
  const [intAgeMax, setIntAgeMax] = useState("");
  const [intLow, setIntLow] = useState("");
  const [intHigh, setIntHigh] = useState("");
  const [intCritLow, setIntCritLow] = useState("");
  const [intCritHigh, setIntCritHigh] = useState("");
  const [intText, setIntText] = useState("");
  const [intSampleType, setIntSampleType] = useState("");
  const [intMethod, setIntMethod] = useState("");
  const [intEffectiveDate, setIntEffectiveDate] = useState("");

  useEffect(() => {
    const deptParam = searchParams.get("department");
    if (deptParam) setDepartment(deptParam);
  }, [searchParams]);

  const loadTests = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api.listTests({
        q: query.trim() || undefined,
        department,
      });
      setTests(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load tests.");
    } finally {
      setLoading(false);
    }
  }, [query, department]);

  useEffect(() => {
    const t = setTimeout(() => void loadTests(), 180);
    return () => clearTimeout(t);
  }, [loadTests]);

  const openTestParameters = async (testId: number) => {
    setError(null);
    try {
      const detail = await api.getTestDetail(testId);
      setActiveTest(detail);
      setIntervalTarget(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load test parameters.");
    }
  };

  const handleCreateTest = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await api.createTest({
        code: newCode,
        name: newName,
        department: newDept,
        price: Number(newPrice || 0),
        specimen_type: newSpecimen.trim() || null,
      });
      setShowCreate(false);
      setNewCode("");
      setNewName("");
      setNewPrice("0");
      setMessage(`Added test ${created.name} (${created.code}).`);
      await loadTests();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create test.");
    }
  };

  const handleUpdateTest = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingTest) return;
    setError(null);
    try {
      const updated = await api.updateTest(editingTest.id, {
        name: editingTest.name,
        department: editingTest.department,
        price: Number(editingTest.price),
        specimen_type: editingTest.specimen_type,
        is_active: editingTest.is_active,
      });
      setEditingTest(null);
      setMessage(`Updated ${updated.code}.`);
      await loadTests();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update test.");
    }
  };

  const handleAddParameter = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeTest) return;
    setError(null);
    try {
      await api.addTestParameter(activeTest.id, {
        parameter_code: paramCode,
        parameter_name: paramName,
        unit: paramUnit.trim() || null,
        result_type: paramType,
        group_name: paramGroup.trim() || null,
        display_order: activeTest.parameters.length + 1,
      });
      setParamCode("");
      setParamName("");
      setParamUnit("");
      setParamGroup("");
      await openTestParameters(activeTest.id);
      await loadTests();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add parameter.");
    }
  };

  const handleToggleParameter = async (param: TestParameter) => {
    if (!activeTest) return;
    try {
      await api.updateTestParameter(param.id, { is_enabled: !param.is_enabled });
      await openTestParameters(activeTest.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not toggle parameter.");
    }
  };

  const handleAddInterval = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeTest || !intervalTarget) return;
    setError(null);
    try {
      await api.addReferenceInterval(intervalTarget.id, {
        gender: intGender,
        age_min_years: intAgeMin ? Number(intAgeMin) : null,
        age_max_years: intAgeMax ? Number(intAgeMax) : null,
        sample_type: intSampleType.trim() || null,
        testing_method: intMethod.trim() || null,
        effective_date: intEffectiveDate || null,
        lower_limit: intLow ? Number(intLow) : null,
        upper_limit: intHigh ? Number(intHigh) : null,
        critical_low: intCritLow ? Number(intCritLow) : null,
        critical_high: intCritHigh ? Number(intCritHigh) : null,
        text_interval: intText.trim() || null,
      });
      setIntLow("");
      setIntHigh("");
      setIntCritLow("");
      setIntCritHigh("");
      setIntText("");
      setIntSampleType("");
      setIntMethod("");
      setIntEffectiveDate("");
      await openTestParameters(activeTest.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save reference interval.");
    }
  };

  const handleToggleIntervalActive = async (intervalId: number, currentActive: boolean) => {
    if (!activeTest) return;
    try {
      await api.updateReferenceInterval(intervalId, { is_active: !currentActive });
      await openTestParameters(activeTest.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update interval status.");
    }
  };

  const handleDeleteInterval = async (intervalId: number) => {
    if (!activeTest) return;
    try {
      await api.deleteReferenceInterval(intervalId);
      await openTestParameters(activeTest.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove interval.");
    }
  };

  return (
    <Layout
      title={
        department !== "ALL"
          ? `Test Management — ${department}`
          : "Test Management & Reference Intervals"
      }
      subtitle="Manage tests, prices, parameters, measurement units, and lab-validated reference intervals."
      actions={
        <div className="flex items-center gap-2">
          <Link
            to="/"
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Back to Dashboard
          </Link>
          {isAdmin && (
            <button
              type="button"
              onClick={() => setShowCreate(true)}
              className="rounded-md bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
            >
              Add New Test
            </button>
          )}
        </div>
      }
    >
      {message && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          {message}
        </div>
      )}
      {error && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Search & Department Filter */}
      <div className="mb-5 flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search tests by code or name..."
          className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
        />
        <select
          value={department}
          onChange={(e) => {
            const val = e.target.value;
            setDepartment(val);
            if (val === "ALL") {
              searchParams.delete("department");
            } else {
              searchParams.set("department", val);
            }
            setSearchParams(searchParams, { replace: true });
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="ALL">All Departments</option>
          {DEPARTMENTS.map((dept) => (
            <option key={dept} value={dept}>
              {dept}
            </option>
          ))}
        </select>
        {department !== "ALL" && (
          <button
            type="button"
            onClick={() => {
              setDepartment("ALL");
              searchParams.delete("department");
              setSearchParams(searchParams, { replace: true });
            }}
            className="rounded-md border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Clear Filter
          </button>
        )}
      </div>

      {/* Catalogue Table */}
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
              <tr>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Test Name</th>
                <th className="px-4 py-3">Department</th>
                <th className="px-4 py-3">Specimen</th>
                <th className="px-4 py-3">Parameters</th>
                <th className="px-4 py-3 text-right">Price</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    Loading test catalogue...
                  </td>
                </tr>
              ) : tests.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    No tests matched your filter.
                  </td>
                </tr>
              ) : (
                tests.map((test) => (
                  <tr key={test.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-xs font-bold text-navy-900">
                      {test.code}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900">{test.name}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{test.department}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {test.specimen_type ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      {test.parameter_count} param(s)
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-800">
                      INR {Number(test.price || 0).toFixed(2)}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          test.is_active
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {test.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <div className="inline-flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => void openTestParameters(test.id)}
                          className="rounded border border-teal-300 bg-teal-50 px-2.5 py-1 text-xs font-semibold text-teal-800 hover:bg-teal-100"
                        >
                          Parameters &amp; Intervals
                        </button>
                        {isAdmin && (
                          <button
                            type="button"
                            onClick={() => setEditingTest(test)}
                            className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                          >
                            Edit
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Test Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-navy-900">Add Laboratory Test</h2>
            <form onSubmit={(e) => void handleCreateTest(e)} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Test Code *
                </label>
                <input
                  type="text"
                  required
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                  placeholder="e.g. FERRITIN"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm uppercase"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Test Name *
                </label>
                <input
                  type="text"
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. Serum Ferritin"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Department *
                </label>
                <select
                  value={newDept}
                  onChange={(e) => setNewDept(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                >
                  {DEPARTMENTS.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Price (INR) *
                  </label>
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    required
                    value={newPrice}
                    onChange={(e) => setNewPrice(e.target.value)}
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Specimen Type
                  </label>
                  <input
                    type="text"
                    value={newSpecimen}
                    onChange={(e) => setNewSpecimen(e.target.value)}
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="rounded-md border border-slate-300 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-md bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
                >
                  Create Test
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Test Modal */}
      {editingTest && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-navy-900">
              Edit Test ({editingTest.code})
            </h2>
            <form onSubmit={(e) => void handleUpdateTest(e)} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Test Name
                </label>
                <input
                  type="text"
                  required
                  value={editingTest.name}
                  onChange={(e) =>
                    setEditingTest({ ...editingTest, name: e.target.value })
                  }
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Department
                </label>
                <select
                  value={editingTest.department}
                  onChange={(e) =>
                    setEditingTest({ ...editingTest, department: e.target.value })
                  }
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                >
                  {DEPARTMENTS.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Price (INR)
                  </label>
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    required
                    value={editingTest.price}
                    onChange={(e) =>
                      setEditingTest({ ...editingTest, price: Number(e.target.value) })
                    }
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Status
                  </label>
                  <select
                    value={editingTest.is_active ? "active" : "inactive"}
                    onChange={(e) =>
                      setEditingTest({
                        ...editingTest,
                        is_active: e.target.value === "active",
                      })
                    }
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="active">Active</option>
                    <option value="inactive">Inactive</option>
                  </select>
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setEditingTest(null)}
                  className="rounded-md border border-slate-300 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-md bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
                >
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Parameters & Reference Intervals Modal */}
      {activeTest && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-xl bg-white shadow-xl">
            <div className="sticky top-0 flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
              <div>
                <div className="font-mono text-xs font-bold text-teal-700">
                  {activeTest.code} · {activeTest.department}
                </div>
                <h2 className="text-lg font-bold text-navy-900">
                  {activeTest.name} — Parameters &amp; Reference Intervals
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setActiveTest(null)}
                className="rounded border border-slate-300 px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
              >
                Close
              </button>
            </div>

            <div className="space-y-5 p-6 text-sm">
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
                Reference intervals are never invented automatically. Administrators should enter
                and validate their laboratory&apos;s analyzer/method-specific biological reference
                intervals below.
              </div>

              <div className="overflow-hidden rounded-lg border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 font-semibold uppercase text-slate-600">
                    <tr>
                      <th className="px-3 py-2 text-left">Parameter</th>
                      <th className="px-3 py-2 text-left">Group</th>
                      <th className="px-3 py-2 text-left">Type / Unit</th>
                      <th className="px-3 py-2 text-left">Configured Reference Intervals</th>
                      <th className="px-3 py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {activeTest.parameters.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="px-3 py-5 text-center text-slate-500">
                          No parameters defined yet.
                        </td>
                      </tr>
                    ) : (
                      activeTest.parameters.map((param) => (
                        <tr key={param.id} className={!param.is_enabled ? "opacity-50" : ""}>
                          <td className="px-3 py-2.5 font-medium text-slate-900">
                            {param.parameter_name}
                            <div className="font-mono text-[10px] text-slate-500">
                              {param.parameter_code}
                            </div>
                          </td>
                          <td className="px-3 py-2.5 text-slate-600">
                            {param.group_name ?? "—"}
                          </td>
                          <td className="px-3 py-2.5">
                            <span className="capitalize">{param.result_type}</span>
                            {param.unit && (
                              <span className="ml-1 font-semibold text-navy-900">
                                ({param.unit})
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-2.5">
                            {param.reference_intervals.length === 0 ? (
                              <span className="text-slate-400">Not configured yet</span>
                            ) : (
                              <div className="space-y-1">
                                {param.reference_intervals.map((ri) => (
                                  <div
                                    key={ri.id}
                                    className={`flex items-center justify-between gap-2 rounded bg-slate-50 px-2 py-1 ${!ri.is_active ? "opacity-50 line-through" : ""}`}
                                  >
                                    <span>
                                      <strong>{ri.gender}</strong>
                                      {ri.age_min_years !== null || ri.age_max_years !== null
                                        ? ` (${ri.age_min_years ?? 0}-${ri.age_max_years ?? "∞"}y)`
                                        : ""}
                                      :{" "}
                                      {ri.text_interval
                                        ? ri.text_interval
                                        : `${ri.lower_limit ?? "—"} – ${ri.upper_limit ?? "—"}`}
                                      {ri.sample_type ? ` · ${ri.sample_type}` : ""}
                                      {ri.testing_method ? ` · ${ri.testing_method}` : ""}
                                      {ri.effective_date ? ` (eff. ${ri.effective_date})` : ""}
                                    </span>
                                    {isAdmin && (
                                      <span className="inline-flex shrink-0 items-center gap-2">
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleToggleIntervalActive(ri.id, ri.is_active)
                                          }
                                          className="text-[11px] font-semibold text-slate-600 hover:underline"
                                        >
                                          {ri.is_active ? "Deactivate" : "Activate"}
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() => void handleDeleteInterval(ri.id)}
                                          className="text-[11px] font-semibold text-red-600 hover:underline"
                                        >
                                          Delete
                                        </button>
                                      </span>
                                    )}
                                  </div>
                                ))}
                              </div>
                            )}
                          </td>
                          <td className="whitespace-nowrap px-3 py-2.5 text-right">
                            {isAdmin && (
                              <div className="inline-flex gap-1.5">
                                <button
                                  type="button"
                                  onClick={() => setIntervalTarget(param)}
                                  className="rounded border border-teal-300 bg-teal-50 px-2 py-1 text-[11px] font-semibold text-teal-800"
                                >
                                  + Interval
                                </button>
                                <button
                                  type="button"
                                  onClick={() => void handleToggleParameter(param)}
                                  className="rounded border border-slate-300 px-2 py-1 text-[11px] text-slate-700"
                                >
                                  {param.is_enabled ? "Disable" : "Enable"}
                                </button>
                              </div>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              {/* Configure Reference Interval Form */}
              {isAdmin && intervalTarget && (
                <form
                  onSubmit={(e) => void handleAddInterval(e)}
                  className="rounded-lg border border-teal-300 bg-teal-50/50 p-4"
                >
                  <div className="mb-3 flex items-center justify-between">
                    <div className="text-xs font-bold text-navy-900">
                      Add Biological Reference Interval for: {intervalTarget.parameter_name}
                    </div>
                    <button
                      type="button"
                      onClick={() => setIntervalTarget(null)}
                      className="text-xs text-slate-600 underline"
                    >
                      Cancel
                    </button>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-4">
                    <select
                      value={intGender}
                      onChange={(e) =>
                        setIntGender(e.target.value as "Any" | "Male" | "Female")
                      }
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="Any">Any Sex</option>
                      <option value="Male">Male</option>
                      <option value="Female">Female</option>
                    </select>
                    <input
                      type="number"
                      step="0.1"
                      placeholder="Min Age (yrs)"
                      value={intAgeMin}
                      onChange={(e) => setIntAgeMin(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="number"
                      step="0.1"
                      placeholder="Max Age (yrs)"
                      value={intAgeMax}
                      onChange={(e) => setIntAgeMax(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="Text range (optional)"
                      value={intText}
                      onChange={(e) => setIntText(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="number"
                      step="0.01"
                      placeholder="Lower Limit"
                      value={intLow}
                      onChange={(e) => setIntLow(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="number"
                      step="0.01"
                      placeholder="Upper Limit"
                      value={intHigh}
                      onChange={(e) => setIntHigh(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="number"
                      step="0.01"
                      placeholder="Critical Low"
                      value={intCritLow}
                      onChange={(e) => setIntCritLow(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="number"
                      step="0.01"
                      placeholder="Critical High"
                      value={intCritHigh}
                      onChange={(e) => setIntCritHigh(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="Sample Type (optional)"
                      value={intSampleType}
                      onChange={(e) => setIntSampleType(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="Methodology (optional)"
                      value={intMethod}
                      onChange={(e) => setIntMethod(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="date"
                      title="Effective Date"
                      value={intEffectiveDate}
                      onChange={(e) => setIntEffectiveDate(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div className="mt-3 flex justify-end">
                    <button
                      type="submit"
                      className="rounded bg-teal-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-700"
                    >
                      Save Reference Interval
                    </button>
                  </div>
                </form>
              )}

              {/* Add Parameter Form */}
              {isAdmin && (
                <form
                  onSubmit={(e) => void handleAddParameter(e)}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-4"
                >
                  <div className="mb-2 text-xs font-bold text-navy-900">
                    Add Parameter to {activeTest.code}
                  </div>
                  <div className="grid gap-2.5 sm:grid-cols-5">
                    <input
                      type="text"
                      required
                      placeholder="Code (e.g. HB)"
                      value={paramCode}
                      onChange={(e) => setParamCode(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs uppercase"
                    />
                    <input
                      type="text"
                      required
                      placeholder="Parameter Name"
                      value={paramName}
                      onChange={(e) => setParamName(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
                    />
                    <input
                      type="text"
                      placeholder="Unit (g/dL, mg/dL)"
                      value={paramUnit}
                      onChange={(e) => setParamUnit(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <select
                      value={paramType}
                      onChange={(e) => setParamType(e.target.value as ResultType)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="numerical">Numerical</option>
                      <option value="qualitative">Qualitative</option>
                      <option value="semi_quantitative">Semi-Quantitative</option>
                      <option value="titre">Titre-based</option>
                    </select>
                  </div>
                  <div className="mt-2.5 flex items-center justify-between gap-2">
                    <input
                      type="text"
                      placeholder="Optional group heading (e.g. DLC, PHYSICAL EXAMINATION)"
                      value={paramGroup}
                      onChange={(e) => setParamGroup(e.target.value)}
                      className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      className="rounded bg-navy-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-navy-800"
                    >
                      Add Parameter
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}
