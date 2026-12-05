"use client";

import React, { useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import AppShell from "@/components/AppShell";
import { apiFetch, PackageInfo, UserInfo } from "@/lib/api";

export default function AdminUsersPage() {
  const [users, setUsers] = useState<UserInfo[]>([]);
  const [packages, setPackages] = useState<PackageInfo[]>([]);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"ENGINEER" | "HEAD_OFFICE" | "ADMIN">("ENGINEER");
  const [selectedPkgIds, setSelectedPkgIds] = useState<number[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  const loadData = async () => {
    const [u, p] = await Promise.all([
      apiFetch<UserInfo[]>("/api/admin/users"),
      apiFetch<PackageInfo[]>("/api/packages"),
    ]);
    setUsers(u);
    setPackages(p);
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, []);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    await apiFetch("/api/admin/users", {
      method: "POST",
      body: JSON.stringify({
        email,
        full_name: fullName,
        password,
        role,
        package_ids: selectedPkgIds,
      }),
    });
    setEmail("");
    setFullName("");
    setPassword("");
    setSelectedPkgIds([]);
    setMsg("User created.");
    loadData();
  };

  const togglePackageForUser = async (u: UserInfo, pkgId: number) => {
    const currentIds = u.packages.map((p) => p.id);
    const nextIds = currentIds.includes(pkgId)
      ? currentIds.filter((id) => id !== pkgId)
      : [...currentIds, pkgId];
    await apiFetch("/api/admin/packages/assign", {
      method: "POST",
      body: JSON.stringify({ user_id: u.id, package_ids: nextIds }),
    });
    loadData();
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <h1 className="text-xl font-bold text-slate-900">User Management & Package Assignment</h1>

        {/* Create User Form */}
        <form
          onSubmit={createUser}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <UserPlus className="h-4 w-4 text-blue-600" />
            Create New User
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Email"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Full Name"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password (min 6 chars)"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as any)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              <option value="ENGINEER">ENGINEER</option>
              <option value="HEAD_OFFICE">HEAD_OFFICE</option>
              <option value="ADMIN">ADMIN</option>
            </select>
          </div>
          {role === "ENGINEER" && (
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span className="font-semibold text-slate-600">Assign Packages:</span>
              {packages
                .filter((p) => !p.is_global)
                .map((p) => (
                  <label key={p.id} className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={selectedPkgIds.includes(p.id)}
                      onChange={() =>
                        setSelectedPkgIds((prev) =>
                          prev.includes(p.id) ? prev.filter((x) => x !== p.id) : [...prev, p.id]
                        )
                      }
                    />
                    {p.name}
                  </label>
                ))}
            </div>
          )}
          <div className="flex items-center gap-3">
            <button
              type="submit"
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700"
            >
              Create User
            </button>
            {msg && <span className="text-xs text-emerald-700">{msg}</span>}
          </div>
        </form>

        {/* Users Table */}
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
              <tr>
                <th className="px-4 py-3 font-semibold">Name</th>
                <th className="px-4 py-3 font-semibold">Email</th>
                <th className="px-4 py-3 font-semibold">Role</th>
                <th className="px-4 py-3 font-semibold">Assigned Packages</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-3 text-xs font-semibold text-slate-800">{u.full_name}</td>
                  <td className="px-4 py-3 text-xs text-slate-600">{u.email}</td>
                  <td className="px-4 py-3">
                    <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                      {u.role}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {u.role === "ENGINEER" ? (
                      <div className="flex flex-wrap gap-2">
                        {packages
                          .filter((p) => !p.is_global)
                          .map((p) => {
                            const assigned = u.packages.some((up) => up.id === p.id);
                            return (
                              <button
                                key={p.id}
                                onClick={() => togglePackageForUser(u, p.id)}
                                className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                                  assigned
                                    ? "border-blue-500 bg-blue-50 text-blue-700"
                                    : "border-slate-200 bg-white text-slate-500"
                                }`}
                              >
                                {p.name} {assigned ? "✓" : "+"}
                              </button>
                            );
                          })}
                      </div>
                    ) : (
                      <span className="text-slate-500">All Packages ({u.role})</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
}
