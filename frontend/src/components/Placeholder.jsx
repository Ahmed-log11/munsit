// Temporary: each page shows what it must contain until the designer's screen replaces it.
export default function Placeholder({ title, items, children }) {
  return (
    <main className="p-6 max-w-4xl mx-auto">
      <h1 className="text-2xl font-bold mb-3">{title}</h1>
      <ul className="list-disc ms-6 mb-6 text-gray-600">
        {items.map((i) => <li key={i}>{i}</li>)}
      </ul>
      {children}
    </main>
  );
}
