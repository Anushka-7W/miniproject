export default function Bubble({ role = 'bot', children }) {
  const isUser = role === 'user';
  return (
    <div className="bubble-row">
      <div className={`avatar ${isUser ? 'you' : ''}`} aria-hidden="true">
        {isUser ? 'Y' : 'H'}
      </div>
      <div className={`bubble ${isUser ? 'user' : ''}`}>
        <span className="who">{isUser ? 'You' : 'Haven'}</span>
        {children}
      </div>
    </div>
  );
}

export function TypingBubble() {
  return (
    <Bubble>
      <span className="typing" role="status" aria-label="Working on it">
        <span />
        <span />
        <span />
      </span>
    </Bubble>
  );
}