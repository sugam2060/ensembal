import Link from "next/link";

export default function NotFound() {
  return (
    <>
      <h1>Not found</h1>
      <p>It does not exist, or you do not have access to it.</p>
      <Link href="/">Home</Link>
    </>
  );
}
