FROM golang:1.26.8 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY *.go ./
RUN CGO_ENABLED=0 go build -buildvcs=false -mod=readonly -trimpath -o /router .
FROM scratch
COPY --from=build /router /router
USER 65532
ENTRYPOINT ["/router"]
