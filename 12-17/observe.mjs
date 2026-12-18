export function observeOrigins(parentHref) {
  const support = {
    originType: typeof globalThis.Origin,
    fromType: typeof globalThis.Origin?.from,
    isSameOriginType: typeof globalThis.Origin?.prototype?.isSameOrigin,
    opaqueGetterType: typeof Object.getOwnPropertyDescriptor(globalThis.Origin?.prototype ?? {}, 'opaque')?.get,
  };
  const values = {
    href: location.href,
    locationOrigin: location.origin,
    selfOrigin: self.origin,
  };

  if (Object.values(support).some((type) => type !== 'function')) {
    return { support, values };
  }

  try {
    const urlOrigin = Origin.from(location.href);
    const documentOrigin = Origin.from(self);
    const referenceOrigin = Origin.from(parentHref);

    return {
      support,
      values: {
        ...values,
        urlOpaque: urlOrigin.opaque,
        documentOpaque: documentOrigin.opaque,
        urlSameAsParent: urlOrigin.isSameOrigin(referenceOrigin),
        documentSameAsParent: documentOrigin.isSameOrigin(referenceOrigin),
        urlSameAsDocument: urlOrigin.isSameOrigin(documentOrigin),
      },
    };
  } catch ({ name, message }) {
    return { support, values, error: { name, message } };
  }
}
