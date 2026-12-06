import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { subscribe } from "../api.js";
import Placeholder from "../components/Placeholder.jsx";

export default function Phone() {
  const { customerId } = useParams();
  const [note, setNote] = useState(null);
  useEffect(() => subscribe(`/customer/${customerId}/notifications`, setNote), [customerId]);

  return (
    <Placeholder title="جوال العميل" items={["Notification: طلبتوا وسوّينا", "The new bundle", "One-tap renewal"]}>
      {note && (
        <div className="border rounded-xl p-4">
          <b>{note.title_ar}</b>
          <p>{note.body_ar}</p>
        </div>
      )}
    </Placeholder>
  );
}
