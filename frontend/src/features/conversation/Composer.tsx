import { ArrowUp } from "lucide-react";
import { type KeyboardEvent, useState } from "react";

interface Props {
  disabled: boolean;
  onSend: (text: string) => void;
}

export function Composer({ disabled, onSend }: Props) {
  const [text, setText] = useState("");
  const ready = text.trim() !== "" && !disabled;

  const submit = () => {
    if (!ready) return;
    onSend(text.trim());
    setText("");
  };
  const onKeyDown = (event: KeyboardEvent) => {
    // isComposing: Enter confirms a word in Hindi and other input methods.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <textarea
        rows={1}
        maxLength={2000}
        value={text}
        placeholder="Ask about your card"
        aria-label="Your question"
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
      />
      <button type="submit" disabled={!ready} aria-label="Send">
        <ArrowUp size={18} strokeWidth={2.4} />
      </button>
    </form>
  );
}
