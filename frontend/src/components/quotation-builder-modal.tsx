"use client";

import { useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { createQuotation } from "@/lib/sales-api";
import { QuotationItem } from "@/lib/types";

const emptyItem = (): QuotationItem => ({
  description: "",
  quantity: "1",
  unit_price: "0",
  sort_order: 0,
});

export function QuotationBuilderModal({
  opportunityId,
  onClose,
  onCreated,
}: {
  opportunityId: number;
  onClose: () => void;
  onCreated: () => void;
}) {
  const [issueDate, setIssueDate] = useState(new Date().toISOString().slice(0, 10));
  const [taxPercent, setTaxPercent] = useState("16");
  const [discountPercent, setDiscountPercent] = useState("0");
  const [items, setItems] = useState<QuotationItem[]>([emptyItem()]);
  const [error, setError] = useState("");

  const totals = useMemo(() => {
    const subtotal = items.reduce(
      (sum, item) =>
        sum + (Number(item.quantity) || 0) * (Number(item.unit_price) || 0),
      0
    );
    const discountAmount = (subtotal * (Number(discountPercent) || 0)) / 100;
    const taxable = subtotal - discountAmount;
    const taxAmount = (taxable * (Number(taxPercent) || 0)) / 100;
    const total = taxable + taxAmount;
    return { subtotal, discountAmount, taxAmount, total };
  }, [items, taxPercent, discountPercent]);

  const mutation = useMutation({
    mutationFn: createQuotation,
    onSuccess: onCreated,
    onError: () => setError("Failed to create quotation. Check the form and try again."),
  });

  function updateItem(index: number, field: keyof QuotationItem, value: string) {
    const next = [...items];
    next[index] = { ...next[index], [field]: value };
    setItems(next);
  }

  function addItem() {
    setItems([...items, emptyItem()]);
  }

  function removeItem(index: number) {
    setItems(items.filter((_, i) => i !== index));
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    mutation.mutate({
      opportunity: opportunityId,
      issue_date: issueDate,
      tax_percent: taxPercent,
      discount_percent: discountPercent,
      items: items.map((item, idx) => ({ ...item, sort_order: idx })),
    });
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-lg bg-white p-6 shadow-lg">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">New Quotation</h2>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="mb-1 block text-sm font-medium text-gray-700">
                Issue date
              </label>
              <input
                type="date"
                required
                value={issueDate}
                onChange={(e) => setIssueDate(e.target.value)}
                className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-medium text-gray-700">
                Tax %
              </label>
              <input
                type="number"
                value={taxPercent}
                onChange={(e) => setTaxPercent(e.target.value)}
                className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-medium text-gray-700">
                Discount %
              </label>
              <input
                type="number"
                value={discountPercent}
                onChange={(e) => setDiscountPercent(e.target.value)}
                className="w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <label className="block text-sm font-medium text-gray-700">
                Line items
              </label>
              <button
                type="button"
                onClick={addItem}
                className="text-xs font-medium text-gray-700 hover:underline"
              >
                + Add item
              </button>
            </div>
            <div className="space-y-2">
              {items.map((item, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <input
                    placeholder="Description"
                    required
                    value={item.description}
                    onChange={(e) => updateItem(idx, "description", e.target.value)}
                    className="flex-1 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
                  />
                  <input
                    type="number"
                    placeholder="Qty"
                    value={item.quantity}
                    onChange={(e) => updateItem(idx, "quantity", e.target.value)}
                    className="w-20 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
                  />
                  <input
                    type="number"
                    placeholder="Unit price"
                    value={item.unit_price}
                    onChange={(e) => updateItem(idx, "unit_price", e.target.value)}
                    className="w-32 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 focus:border-gray-900 focus:outline-none"
                  />
                  {items.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeItem(idx)}
                      className="text-sm text-red-600 hover:underline"
                    >
                      Remove
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-md bg-gray-50 p-3 text-right text-sm">
            <p className="text-gray-500">
              Subtotal: KES {totals.subtotal.toLocaleString()}
            </p>
            <p className="text-gray-500">
              Discount: KES {totals.discountAmount.toLocaleString()}
            </p>
            <p className="text-gray-500">
              Tax: KES {totals.taxAmount.toLocaleString()}
            </p>
            <p className="font-semibold text-gray-900">
              Total: KES {totals.total.toLocaleString()}
            </p>
          </div>

          {error && <p className="text-sm text-red-600">{error}</p>}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-md border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-100"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={mutation.isPending}
              className="rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
            >
              {mutation.isPending ? "Saving..." : "Create Quotation"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}