type Props = { title: string; stage?: string };

/** Empty page used until the real screen is built in its plan stage. */
export default function PlaceholderPage({ title, stage }: Props) {
  return (
    <div className="grid h-full place-items-center">
      <div className="rounded-xl border border-dashed border-line bg-surface px-10 py-12 text-center">
        <h2 className="text-xl font-semibold">{title}</h2>
        <p className="mt-2 text-sm text-muted">
          {stage ? `This screen is built in ${stage}.` : "Use the sidebar to open a screen."}
        </p>
      </div>
    </div>
  );
}
