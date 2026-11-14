"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { buttonClass } from "@/components/ui/button";
import { fetchInvoice, recordPayment } from "@/lib/finance-api";

export default function InvoiceDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const queryClient = useQueryClient();
  const [showPayment, setShowPayment] = useState(false);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("mpesa");
  const [reference, setReference] = useState("");
  const [paidOn, setPaidOn] = useState(new Date().toISOString().slice(0, 10));
  const [error, setError] = useState("");

  const { data: invoice, isLoading, isError } = useQuery({
    queryKey: ["invoice", id],
    queryFn: () => fetchInvoice(id),
    enabled: !Number.isNaN(id),
  });

  const mutation = useMutation({
    mutationFn: () =>
      recordPayment({ invoice: id, amount, method, reference, paid_on: paidOn }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoice", id] });
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      setShowPayment(false);
      setAmount("");
      setReference("");
      setError("");
    },
    onError: () => setError("Failed to record payment. Check the amount and try again."),
  });

  if (isLoading) return <div className="p-8 text-sm text-gray-500">Loading...</div>;
  if (isError || !invoice)
    return <div className="p-8 text-sm text-red-600">Invoice not found.</div>;

  return (
    <div className="p-8">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold text-gray-900">{invoice.reference}</h1>
        <Link href={`/dashboard/invoices/${invoice.id}/print`} className={buttonClass("secondary")}>
          Print / PDF
        </Link>
      </div>
      <p className="mb-6 text-sm text-gray-500">
        {invoice.client_name}
        {invoice.project_name ? ` / ${invoice.project_name}` : ""}
      </p>

      <div className="grid max-w-2xl grid-cols-2 gap-4 rounded-lg border border-gray-200 bg-white p-6 text-sm">
        <div>
          <p className="text-gray-500">Status</p>
          <p className="font-medium text-gray-900">{invoice.status.replace("_", " ")}</p>
        </div>
        <div>
          <p className="text-gray-500">Due Date</p>
          <p className="font-medium text-gray-900">{invoice.due_date}</p>
        </div>
        <div>
          <p className="text-gray-500">Total</p>
          <p className="font-medium text-gray-900">
            KES {Number(invoice.total).toLocaleString()}
          </p>
        </div>
        <div>
          <p className="text-gray-500">Paid</p>
          <p className="font-medium text-gray-900">
            KES {Number(invoice.amount_paid).toLocaleString()}
          </p>
        </div>
        <div>
          <p className="text-gray-500">Balance Due</p>
          <p className="font-semibold text-gray-900">
            KES {Number(invoice.balance_due).toLocaleString()}
          </p>
        </div>
      </div>

      <h2 className="mb-3 mt-8 text-sm font-semibold text-gray-900">Items</h2>
      <div className="max-w-2xl space-y-1 rounded-lg border border-gray-200 bg-white p-4 text-sm">
        {invoice.items.map((item) => (
          <div key={item.id} className="flex justify-between text-gray-600">
            <span>
              {item.description} ({Number(item.quantity)} x KES{" "}
              {Number(item.unit_price).toLocaleString()})
            </span>
            <span>KES {Number(item.line_total).toLocaleString()}</span>
          </div>
        ))}
      </div>

      <div className="mb-3 mt-8 flex max-w-2xl items-center justify-between">
        <h2 className="text-sm font-semibold text-gray-900">Payments</h2>
        {invoice.status !== "paid" && invoice.status !== "cancelled" && (
          <button
            onClick={() => setShowPayment(!showPayment)}
            className="rounded-md bg-gray-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-gray-800"
          >
            Record Payment
          </button>
        )}
      </div>

      {showPayment && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setError("");
            mutation.mutate();
          }}
          className="mb-4 max-w-2xl space-y-3 rounded-lg border border-gray-200 bg-white p-4"
        >
          <div className="grid grid-cols-2 gap-3">
            <input
              type="number"
              required
              placeholder="Amount"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
            />
            <select
              value={method}
              onChange={(e) => setMethod(e.target.value)}
              className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
            >
              <option value="mpesa">M-Pesa</option>
              <option value="bank_transfer">Bank Transfer</option>
              <option value="cash">Cash</option>
              <option value="card">Card</option>
              <option value="other">Other</option>
            </select>
            <input
              placeholder="Reference (e.g. M-Pesa code)"
              value={reference}
              onChange={(e) => setReference(e.target.value)}
              className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
            />
            <input
              type="date"
              required
              value={paidOn}
              onChange={(e) => setPaidOn(e.target.value)}
              className="rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
            />
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <button
            type="submit"
            disabled={mutation.isPending}
            className="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
          >
            {mutation.isPending ? "Saving..." : "Save Payment"}
          </button>
        </form>
      )}

      {invoice.payments.length === 0 ? (
        <p className="text-sm text-gray-400">No payments recorded yet.</p>
      ) : (
        <div className="max-w-2xl space-y-2">
          {invoice.payments.map((p) => (
            <div
              key={p.id}
              className="flex items-center justify-between rounded-md border border-gray-200 bg-white p-3 text-sm"
            >
              <span className="text-gray-900">
                KES {Number(p.amount).toLocaleString()} via {p.method.replace("_", " ")}
              </span>
              <span className="text-gray-500">
                {p.paid_on}
                {p.reference ? ` / ${p.reference}` : ""}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
