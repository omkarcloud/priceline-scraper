"""The GraphQL operations /priceline/* sends to www.priceline.com/pws/v0/pcln-graph/.

Each text is the site's own: the query its page sends (flight details, the
flight price guide, the car search), or the query rebuilt from the page's
script where the page sends only a hash of it (the hotel details page) or
renders the first answer on the server (hotel and flight listings). The
server has introspection off, so the selection is what the pages ask for.
Captured 2026-12-10.
"""

# getStandaloneHotelListings: the hotel list of a place: rows, total, filter options (the listings page's own query, rebuilt from its script).
HOTEL_LISTINGS_OPERATION = "getStandaloneHotelListings"
HOTEL_LISTINGS = """
fragment filters on HotelListingSearchSummary {
    filters(filterOptions: $filterOptions) {
      filterType
      flexibleFilter
      options {
        count
        description
        label
        placeholder
        value
        children {
          count
          label
          value
        }
      }
      title
      subTitle
    }
    appliedFilterSummary(memberTier: $memberTier) {
      label
      value
      filterType
    }
    dynamicFilters(memberTier: $memberTier) {
      filterType
      value
      label
      isSelected
      count
    }
  }

  
  fragment sort on HotelListingSearchSummary {
    sort {
      options {
        isSelected
        label
        value
      }
      title
    }
  }

  
  fragment location on HotelListingSearchSummary {
    location {
      id
      city
      stateCode
      stateName
      countryCode
      countryName
      name
      googleMapsStaticImageUrl
      centerGeoCoordinate {
        latitude
        longitude
      }
      area {
        id
      }
    }
  }

  
  fragment pagination on HotelListingSearchSummary {
    pagination {
      offset
      pageSize
      searchLabel
      totalAvailableHotels
    }
  }

  query getStandaloneHotelListings(
    $appCode: String!
    $cguid: ID!
    $context: RequestContext
    $filters: [HotelListingsSearchFilterInput!]
    $locationSearch: HotelListingsLocationSearchInput!
    $traitBadgesPageType: String!
    $isWhiteLabel: Boolean = false
    $isDesktop: Boolean = false
    $pagination: HotelListingsPaginationInput
    $requestDetails: HotelListingInput!
    $sort: HotelListingSortType
    $filterOptions: HotelListingsSearchFilterOptions
    $memberTier: String
    $selectedAmenities: [String!]
    $firstName: String
    $listingType: ListingType
    $pageType: HotelListingsPageType
    $includeZonePolygon: Boolean = false
  ) {
    standaloneHotelListings(
      context: $context
      filters: $filters
      locationSearch: $locationSearch
      pagination: $pagination
      requestDetails: $requestDetails
      sort: $sort
      listingType: $listingType
      pageType: $pageType
    ) {
      closedUserGroupItems {
        __typename
        isActive
        activeValue
        inactiveValue
        ... on CugDorSwitchItem {
          title
          description
        }
        ... on CugDorClaimItem {
          icon
          promoText
          actionText
        }
      }

      accomAnchorPOIInfos @skip(if: $isWhiteLabel) {
        id
        latitude
        longitude
        name
        eventIcon {
          source
          alt
        }
      }
      listings {
        ... on RtlHotelListing {
          hotelInfo {
            id
            amenities(filter: LIST) {
              name
              code
            }
            brand {
              name
              ownerName
              brandId
            }
            geoCoordinate {
              latitude
              longitude
            }
            images(imageLimit: 5, imageFilterParams: { amenities: $selectedAmenities }) {
              fastlyUrl
              source
              alt
            }
            isFavorite(cguid: $cguid)
            location {
              id
              city
              stateCode
              countryCode
              name
              timeZone
            }
            name
            neighborhood {
              id
              name
            }
            propertyInfo {
              hotelThemes
              type
            }
            starLevelText
            starRating
            streetAddress
            traitBadges(appCode: $appCode, pageType: $traitBadgesPageType, isWhiteLabel: $isWhiteLabel) {
              code
              label
              category
            }
            reviewInfo {
              reviewSummary {
                scores {
                  label
                  score
                }
                total {
                  label
                }
              }
            }
            shortDescription @include(if: $isDesktop)
          }
          distanceFromLocation {
            label
          }
          sponsoredInfo {
            clickTrackingUrl
            impressionTrackingUrl
            label
          }
          minRateSummary {
            pclnId
            cancellationPolicy {
              label
              cancelDate
            }
            merchandisingOptions(clientDisplayCopy: { firstName: $firstName }) {
              description
              label
              subType
              type
            }
            paymentDisclaimer
            upsellDisclaimer(clientDisplayCopy: { firstName: $firstName })
            rtlRateBookingDetails {
              gid
              isMerchantOfRecord
              programName
            }
            summaryOfCharges {
              label
              displayAmount
              type
            }
            minPrice: price {
              amount
              ctaText
              currencyCode
              currencyPrefix
              description
              formattedAmount
              formattedDisplayAmount
              priceDisplayRegulation
              savings
              savingsPercentage
              strikePrice
            }
            nightlyPerRoomExcludingTax: price(priceType: NIGHTLY_PER_ROOM_EXCLUDING_TAX) {
              amount
              currencyPrefix
              formattedDisplayAmount
            }
            grandTotalExcludingTax: price(priceType: GRAND_TOTAL_EXCLUDING_TAX) {
              amount
              currencyCode
              currencyPrefix
              description
              formattedAmount
              formattedDisplayAmount
              strikePrice
              savings
              savingsPercentage
            }
            nightlyAllRoomsPriceExcludingTax: price(priceType: NIGHTLY_ALL_ROOMS_PRICE_EXCLUDING_TAX) {
              amount
              currencyCode
              currencyPrefix
              description
              formattedDisplayAmount
              strikePrice
              savings
              savingsPercentage
            }
            exclusivePerStay: price(priceType: EXCLUSIVE_PER_STAY) {
              amount
            }
            preAndPostPaidTaxes: price(priceType: TOTAL_PRE_AND_POST_PAID_TAXES_PER_STAY) {
              description
              amount
              currencyPrefix
              formattedAmount
            }
            preAndPostPaidFees: price(priceType: TOTAL_PRE_AND_POST_PAID_FEES_EXCLUDING_TAX_PER_STAY) {
              amount
            }
            grandTotal: price(priceType: TOTAL) {
              currencyPrefix
              amount
              description
              formattedAmount
              formattedDisplayAmount
              savings
              strikePrice
            }
            urgencyMessaging
          }
          soldOutMessage
          soldOutCtaText
          soldOutAnnouncement
          availableResultsLabel
        }
        ... on SopqHotelListing {
          hotelInfo {
            id
            name
            productDescription {
              label
              description
            }
            images {
              alt
              source
              fastlyUrl
              type
            }
            amenities(filter: LIST) {
              category {
                id
                text
              }
              code
              name
            }
            location {
              id
              name
              city
              stateCode
              countryCode
              timeZone
            }
            neighborhood {
              id
              name
              description
              zonePolygon @include(if: $includeZonePolygon) {
                geoCoordinates {
                  latitude
                  longitude
                }
                centerGeoCoordinate {
                  latitude
                  longitude
                }
              }
            }
            guaranteedBrands {
              brands {
                logo {
                  alt
                  source
                }
              }
            }
            starLevelText
            traitBadges(appCode: $appCode, pageType: $traitBadgesPageType, isWhiteLabel: $isWhiteLabel) {
              code
              label
              category
            }
            reviewInfo {
              reviewSummary {
                scores {
                  label
                  score
                }
                total {
                  label
                }
              }
            }
          }
          minRateSummary {
            pclnId

            merchandisingOptions {
              description
              label
              subType
              type
            }
            summaryOfCharges {
              label
              displayAmount
              type
            }
            minPrice: price {
              amount
              currencyCode
              currencyPrefix
              description
              formattedAmount
              formattedDisplayAmount
              priceDisplayRegulation
              savings
              ctaText
              savingsPercentage
              strikePrice
            }
            nightlyPerRoomExcludingTax: price(priceType: NIGHTLY_PER_ROOM_EXCLUDING_TAX) {
              amount
              currencyPrefix
              formattedDisplayAmount
            }
            grandTotalExcludingTax: price(priceType: GRAND_TOTAL_EXCLUDING_TAX) {
              amount
              currencyCode
              currencyPrefix
              description
              formattedAmount
              formattedDisplayAmount
              strikePrice
              savings
              savingsPercentage
            }
            nightlyAllRoomsPriceExcludingTax: price(priceType: NIGHTLY_ALL_ROOMS_PRICE_EXCLUDING_TAX) {
              amount
              currencyCode
              currencyPrefix
              description
              formattedDisplayAmount
              strikePrice
              savings
              savingsPercentage
            }
            preAndPostPaidTaxes: price(priceType: TOTAL_PRE_AND_POST_PAID_TAXES_PER_STAY) {
              description
              amount
              currencyPrefix
              formattedAmount
            }
            grandTotal: price(priceType: TOTAL) {
              amount
              currencyCode
              currencyPrefix
              description
              formattedAmount
              formattedDisplayAmount
              savings
              strikePrice
            }
            upsellDisclaimer
          }
          productType
        }
      }
      priceGuidance {
        description
        label
        title
        starLevelInsights {
          description
          label
          priceRange {
            max
            median
            min
          }
        }
      }
      searchSummary {
        ...filters
        ...sort
        ...location
        ...pagination
      }
    }
  }
"""

# getInventoryQlContent: one hotel's content, no dates needed.
HOTEL_CONTENT_OPERATION = "getInventoryQlContent"
HOTEL_CONTENT = """
query getInventoryQlContent(
    $appc: String!
    $appId: String!
    $authToken: String
    $cguid: String
    $favoriteCguid: ID!
    $includeIsFavorite: Boolean!
    $includeSplitReviewSummary: Boolean!
    $hotelId: String!
    $isWhiteLabel: Boolean!
    $skipTopContent: Boolean!
  ) {
    rtlHotelDetails(hotelId: $hotelId, context: { appCode: $appc, cguid: $cguid, authToken: $authToken }) {
      banners {
        heading
        text
        type
      }
      hotelInfo {
        address
        imageGroups {
            groupName
            images {
              alt
              fastlyUrl
              pclnTags {
                tagId
              }
              source
              type
            }
          }
        amenityCategories {
          amenities {
            code
            images {
              fastlyUrl
              alt
            }
            name
          }
          id
          images {
            alt
            fastlyUrl
          }
          text
        }
        amenities {
          code
          name
        }
        badges
        traitBadges(appCode: $appc, pageType: "DETAILS", cguid: $cguid, isWhiteLabel: $isWhiteLabel) {
          code
          label
          category
        }
        brand {
          aiBrandDescription
          ownerName
          name
        }
        description
        geoCoordinate {
          latitude
          longitude
        }
        propertyPolicies {
          type
          label
          description {
            highlight
            listHeader
            policyList
            title
          }
        }
        policySummary {
          sections {
            title
            items {
              detail
            }
          }
        }
        id
        images {
          alt
          fastlyUrl
          pclnTags {
            tagId
          }
        }
        importantInfo
        isFavorite(cguid: $favoriteCguid) @include(if: $includeIsFavorite)
        location {
          city
          countryCode
          countryName
          googleMapsStaticImageUrl
          id
          stateCode
          stateName
          zoneId
        }
        name
        neighborhood {
          aiAreaDescription
          name
        }
        propertyInfo {
          aiPropertyReviewSummary
          hotelThemes
          recentlyOpened
          recentlyRenovated
          taxId
          type
        }
        reviewInfo @include(if: $includeSplitReviewSummary) {
          reviewSummary {
            summarySections {
              body
              title
            }
            disclaimer
          }
        }
        starLevelToolTip
        starLevelText
        starRating
        sustainability {
          sustainableText
          sustainablePractices {
            title
            descriptions
          }
        }
      }
      topContent: hotelInfo @skip(if: $skipTopContent) {
        
  topReasonsToBook(appId: $appId, appCode: $appc) {
    description
    title
    type
  }
  topAmenities: amenities(filter: TOP) {
    name
    code
    images {
      fastlyUrl
    }
  }

      }
      mediaContent: hotelInfo {
        mediaContent(appId: $appId, appCode: $appc) {
          headerText
          featureText
          imageUrl
          imageCount
          type
        }
      }
      searchInfo {
        chainCode
        brandId
        isSingleBookableNHAUnit
      }
    }
  }
"""

# RtlHotelStandaloneDetails: one hotel's rooms and rates for a stay.
HOTEL_ROOMS_OPERATION = "RtlHotelStandaloneDetails"
HOTEL_ROOMS = """
query RtlHotelStandaloneDetails(
    $appc: String!
    $appId: String!
    $authToken: String
    $cguid: String
    $clientDisplayCopy: MerchandisingStringCompletion
    $currency: String!
    $hotelId: String!
    $hotelRequest: HotelDetailsInput!
    $filters: [HotelRoomRatesFilterInput!]
    $includeAiAmenities: Boolean!
    $includeNightlyWithFees: Boolean!
    $isCartMultiRoom: Boolean!
    $price: Float!
    $priceComparisonType: SummaryPriceTypes
    $skipQdp: Boolean!
    $skipTopContent: Boolean!
    $upsellStringCompletion: UpsellStringCompletion
    $noAvailabilityFromCheckout: Boolean
  ) {
    rtlHotelDetails(hotelId: $hotelId, context: { appCode: $appc, cguid: $cguid, authToken: $authToken }, filters: $filters) {
      id
      accomAnchorPOIInfos(hotelRequest: $hotelRequest)   {
        name
        eventIcon {
          source
          alt
        }
        id
        latitude
        longitude
        hotelToAnchorDistanceLabel
      }
      topContent: hotelInfo(hotelRequest: $hotelRequest) @skip(if: $skipTopContent) {
        
  topReasonsToBook(appId: $appId, appCode: $appc) {
    description
    title
    type
  }
  topAmenities: amenities(filter: TOP) {
    name
    code
    images {
      fastlyUrl
    }
  }

      }
      aiContent: hotelInfo(hotelRequest: $hotelRequest) {
        
  personalizedReasons {
    title
    reasons {
      title
      description
      icon
    }
  }
  aiAmenities: amenities(filter: CURATED) @include(if: $includeAiAmenities) {
    name
    iconName
    images {
      source
      fastlyUrl
      alt
    }
  }
  slideShowImages: images(slideShow: true) {
    fastlyUrl
    alt
    motion {
      origin
      from {
        x
        y
        scale
      }
      to {
        x
        y
        scale
      }
    }
  }

      }
      minRateSummary(hotelRequest: $hotelRequest) {
        merchandisingOptions {
          type
          label
        }
        price {
          amount
          ctaText
          currencyCode
          currencyPrefix
          description
          formattedAmount
          formattedDisplayAmount
          formattedStrikePrice
          priceDisplayRegulation
          savings
          savingsPercentage
          strikePrice
        }
        nightlyPerRoomExcludingTax: price(priceType: NIGHTLY_PER_ROOM_EXCLUDING_TAX) @include(if: $includeNightlyWithFees) {
          currencyPrefix
          formattedDisplayAmount
        }
        nightlyAllRoomsExcludingTax: price(priceType: NIGHTLY_ALL_ROOMS_PRICE_EXCLUDING_TAX) {
          amount
          description
          formattedAmount
          priceDisplayRegulation
          savings
          savingsPercentage
          strikePrice
        }
        nightlyRateIncludingTaxesAndFees: price(priceType: NIGHTLY_RATE_INCLUDING_TAXES_AND_FEES) {
          amount
          currencyCode
          currencyPrefix
          formattedAmount
        }
        propertyFeesPerStay: price(priceType: PROPERTY_FEES_PER_STAY ) {
          amount
          currencyPrefix
          formattedAmount
        }
        taxesAndFeesPerStay: price(priceType: TAXES_AND_FEES_PER_STAY ) {
          currencyPrefix
          amount
          formattedAmount
        }
        totalPrice: price(priceType: TOTAL) {
          amount
          description
          formattedAmount
          formattedDisplayAmount
          formattedStrikePrice
          priceDisplayRegulation
          strikePrice
          currencyPrefix
        }
        grandTotal: price(priceType: TOTAL ) {
          currencyPrefix
          amount
          description
          formattedAmount
          formattedDisplayAmount
          formattedStrikePrice
          savings
          strikePrice
        }
        grandTotalExcludingTax: price(priceType: GRAND_TOTAL_EXCLUDING_TAX) {
          amount
          description
          formattedAmount
          formattedDisplayAmount
          formattedStrikePrice
          currencyPrefix
          strikePrice
        }
        rtlRateBookingDetails {
          promptUserToNativeApp
        }
      }
      rateAvailability (
        hotelRequest: $hotelRequest
        noAvailabilityFromCheckout: $noAvailabilityFromCheckout
        previousDisplayPrice: { price: $price, currencyCode: $currency, priceComparisonType: $priceComparisonType }
      ) @skip(if: $skipQdp) {
        message
        title
        type
      }
      ...RtlRateFilterSummaryFragment
      ...RtlRoomsFragment
      searchInfo(hotelRequest: $hotelRequest) {
        itemKey
      }
    }
  }
  
  fragment RtlRateFilterSummaryFragment on RtlHotelDetails {
    rateFilterSummary(hotelRequest: $hotelRequest) {
      filters {
        filterType
        flexibleFilterType
        label
        options {
          label
          value
        }
        value
      }
    }
  }

  
  fragment RtlRoomsFragment on RtlHotelDetails {
    rooms(hotelRequest: $hotelRequest) {
      amenities {
        category {
          text
        }
        code
        name
        images {
          alt
          fastlyUrl
          pclnTags {
            tagId
          }
          type
        }
        type
      }
      cardDisplay
      description
      facilities
      images {
        alt
        fastlyUrl
        pclnTags {
          tagId
        }
        type
      }
      rates {
        ... on RtlAvailableRoomRate {
          amenities {
            category {
              text
            }
            code
            name
            type
          }
          benefitTiers {
            benefits
          }
          rtlRateBookingDetails {
            basketItemContext @include(if: $isCartMultiRoom)
            gid
            isMerchantOfRecord
            programName
          }
          cancellationPolicy {
            description
            label
            cancelDate
          }
          preAndPostPaidTaxes: price(priceType: TOTAL_PRE_AND_POST_PAID_TAXES_PER_STAY) {
            description
            amount
            currencyPrefix
            formattedAmount
          }
          mandatoryFee: price(priceType: NIGHTLY_MANDATORY_FEE_AMOUNT_PER_ROOM) {
            description
          }
          merchandisingOptions(clientDisplayCopy: $clientDisplayCopy) {
            label
            type
            subType
          }
          metaDisclaimer
          minPrice: price(priceType: MIN_PRICE) {
            amount
            description
            currencyCode
            currencyPrefix
            formattedAmount
            formattedDisplayAmount
            formattedStrikePrice
            priceDisplayRegulation
            savingsPercentage
            savings
            strikePrice
            ctaText
          }
          nightlyPerRoomExcludingTax: price(priceType: NIGHTLY_PER_ROOM_EXCLUDING_TAX)
            @include(if: $includeNightlyWithFees) {
            currencyPrefix
            formattedDisplayAmount
          }
          nightlyAllRoomsExcludingTax: price(priceType: NIGHTLY_ALL_ROOMS_PRICE_EXCLUDING_TAX) {
            amount
            description
            formattedAmount
            priceDisplayRegulation
            strikePrice
            savings
            savingsPercentage
          }
          nightlyRateIncludingTaxesAndFees: price(priceType: NIGHTLY_RATE_INCLUDING_TAXES_AND_FEES) {
            amount
            currencyCode
            currencyPrefix
            formattedAmount
          }
          paymentDisclaimer
          priceKey
          pricedOccupancyDisclaimer
          totalPreAndPostPaidTaxesPerStay: price(priceType: TOTAL_PRE_AND_POST_PAID_TAXES_PER_STAY) {
            amount
            currencyCode
            currencyPrefix
            formattedAmount
          }
          totalFeesExcludingTax: price(priceType: TOTAL_PRE_AND_POST_PAID_FEES_EXCLUDING_TAX_PER_STAY) {
            amount
            currencyCode
            currencyPrefix
            description
            formattedAmount
            formattedDisplayAmount
          }
          propertyFeesPerStay: price(priceType: PROPERTY_FEES_PER_STAY) {
            amount
            currencyCode
            currencyPrefix
            formattedAmount
          }
          rateIdentifier
          taxesAndFeesPerStay: price(priceType: TAXES_AND_FEES_PER_STAY) {
            amount
            currencyCode
            currencyPrefix
            formattedAmount
          }
          totalPrice: price(priceType: TOTAL) {
            amount
            description
            formattedAmount
            formattedDisplayAmount
            formattedStrikePrice
            priceDisplayRegulation
            strikePrice
            savings
            savingsPercentage
            currencyPrefix
          }
          totalPriceExcludingTaxesAndFeePerStay: price(priceType: EXCLUSIVE_PER_STAY) {
            amount
            formattedAmount
          }
          totalPriceIncludingTaxesAndFeePerStay: price(priceType: INCLUSIVE_PER_STAY) {
            amount
            formattedAmount
          }
          grandTotalExcludingTax: price(priceType: GRAND_TOTAL_EXCLUDING_TAX) {
            amount
            description
            formattedAmount
            formattedDisplayAmount
            formattedStrikePrice
            currencyPrefix
            strikePrice
            savings
          }
          summaryOfCharges {
            label
            displayAmount
            type
          }
          totalRatesRemaining @include(if: $isCartMultiRoom)
          unlockedDealDisclaimer
          upsellDisclaimer(clientDisplayCopy: $upsellStringCompletion)
          urgencyMessaging
        }
        ... on RtlSoldOutRoomRate {
          disclaimer
          label
        }
      }
      roomProperties
      beddingDescription
      maxOccupancy
      roomSize
      summary
    }
  }
"""

# getReviewsByHotelIds: one page of a hotel's guest reviews.
HOTEL_REVIEWS_OPERATION = "getReviewsByHotelIds"
HOTEL_REVIEWS = """
query getReviewsByHotelIds(
 $hotelIds: [ID!]!
 $input: HtlReviewRequestContext
 $limit: Int
 $offset: Int
 $sort: HotelReviewSortTypes
 $filters: [HotelReviewFiltersInput]
 $skipFilterSummary: Boolean!
) {
    reviewsByHotelIds(hotelIds: $hotelIds, input: $input){
      hotelId
      hotelReviews(
 limit: $limit
 offset: $offset
 sort: $sort
 filters: $filters
) {
        currentPage
        reviews {
          positiveRemark: text(feedbackType: POSITIVE)
          negativeRemark: text(feedbackType: NEGATIVE)
          genericText: text(feedbackType: GENERAL)
          scores {
            type
            score
            label
          }
          reviewerInfo {
            name
            travelerType {
              type
              label
            }
            location
          }
          reviewId
          entryDate
        }
        totalPages
        totalReviews
      }
      reviewSummary {
        scores {
          type
          label
          score
        }
        total {
          count
          label
        }
      }
      filterSummary @skip(if: $skipFilterSummary) {
        sortOptions {
          value
          label
        }
        filters {
          filterType
          title
          options {
            count
            label
            value
            sublabel
          }
        }
      }
    }
  }
"""

# getSimilarRetailHotels: hotels like one hotel, priced for a stay.
HOTEL_SIMILAR_OPERATION = "getSimilarRetailHotels"
HOTEL_SIMILAR = """
query getSimilarRetailHotels(
    $addErrToResponse: Boolean
    $appCode: HotelAppCodeEnum
    $cguid: ID
    $checkIn: HyphenatedDateString
    $checkOut: HyphenatedDateString
    $currencyCode: HotelCurrencyEnum
    $hotelIds: [ID]
    $isRetail: Boolean
    $maxRequested: Int
    $refClickID: String
    $rguid: ID
    $rID: ID
    $roomCount: Int
    $visitId: String
  ) {
    similarRetailHotels(
      addErrToResponse: $addErrToResponse
      appCode: $appCode
      cguid: $cguid
      checkIn: $checkIn
      checkOut: $checkOut
      currencyCode: $currencyCode
      hotelIds: $hotelIds
      isRetail: $isRetail
      maxRequested: $maxRequested
      rguid: $rguid
      refClickID: $refClickID
      rID: $rID
      roomCount: $roomCount
      visitId: $visitId
    ) {
      rguid
      errorMessage
      similarRetailHotels {
        price {
          averageNightlyPrice
          currencyCode
          grandTotal
          taxedAndFees
          priceDisplayRegulation
          grandTotalExcludingTax
        }
        id
        comparedToID
        name
        zoneId
        starRating
        reviewScore
        lat
        lon
        sameZone
        similarStarRating
        similarReviewScore
        thumbnail
      }
    }
  }
"""

# getHotelsPriceGuidance: a city's hotel prices per date and star level.
HOTEL_PRICE_GUIDANCE_OPERATION = "getHotelsPriceGuidance"
HOTEL_PRICE_GUIDANCE = """
query getHotelsPriceGuidance(
    $appCode: HotelAppCodeEnum
    $currency: String
    $endDate: String
    $entityId: ID
    $entityType: String
    $product: String
    $startDate: String
    $includeMandPropFees: Boolean = false
  ) {

    hotelsPriceGuidance(
      appCode: $appCode
      currency: $currency
      endDate: $endDate
      entityId: $entityId
      entityType: $entityType
      product: $product
      startDate: $startDate
    ) {
      data {
        datePriceMap {
          date
          values {
            minPrice
            maxPrice
            avgPrice
            starRating
            product
            minPriceIncMandPropFees @include(if: $includeMandPropFees)
            avgPriceIncMandPropFees @include(if: $includeMandPropFees)
            maxPriceIncMandPropFees @include(if: $includeMandPropFees)
          }
        }
        entityType
      }
    }
  }
"""

# airSearchResp: the flight list of a search (the listings page's own query, rebuilt from its script).
FLIGHT_SEARCH_OPERATION = "airSearchResp"
FLIGHT_SEARCH = """
query airSearchResp($input: AirSearchReq) {
    airSearchResp(input: $input) {
      
  airline {
    code
    name
    smallImage
  }
  airport {
    code
    name
    city
    isoCountryCode
    state
    country
  }
  listingsMetaData {
    searchSessionKey
    requestId
    hasExpressDeal
    minimumRetailPrice
    minimumListingPrice
    nonStopPrice
    tripType
    lowerBound
    upperBound
    totalItineraries
    totalFilteredItineraries
    latencyHit
    selectedPackagePrice
    isProposalPricingMissing
    creditAvailableSummary {
      creditAvailable
      airlineName
      changeFee
    }
  }
  error {
    code
    desc
    message
    status
		reason
		reason_code
  }
  displayableCarriers

  listings {
    
  ... on AirExpressDealsCandidates {
    isExpressDeal
    isFused
    id: exID
    itemKey
    priceKey
    sameDayDepartHoursBeforeTravel
    sameDayDepartMinsBeforeTravelDial
    tripType
    listingPosition
    exdOpenJaw: openJaw
    budgetSaver {
      tag
      longCopy
      shortCopy
    }
    totalPriceWithDecimal {
      dollar
      cents
      price
    }
    price {
      type
      currencyCode
      currencySymbol
      amount
      dollar
      cents
    }

    fareBrands {
      price {
        type
        amount
      }
    }
    slice {
      id
      sliceKey
      stopsText
      maximumStops
      cabinClass
      mayArriveNextDay
      carryOnBagAllowed
      checkedBagAllowed
      carryOnBagOption
      allowedEquipment
      arrivalText
      partOfDay
      ancillaries {
        name
        inclusion
        description
      }
      arrivalWindow {
        start
        end
        exclusionStart
        exclusionEnd
      }
      departureWindow {
        start
        end
        exclusionStart
        exclusionEnd
        timeRange
      }
      origin {
        code
        openJawCopy
      }
      destination {
        code
        openJawCopy
      }
      alternateOriginAirport
      alternateDestinationAirport
    }
    pricingInfo {
      currencyCode
      totalFare: totalTripCost
      comparativeRetailPrice
      savings {
        inPercent
        inDollars
      }
    }
    pricingMerchandisings {
      value
      colorScheme
    }
  }

    
  ... on AirListingsRtlItinerary {
    isExchangeFlight
    id
    itemKey
    priceKey
    hasRecommendedBundleProposal
    seatsAvailable
    isFused
    isBEC
    listingPosition
    fareBrands {
      priceKey
      isSelected
      ancillaryInclusionInfo
      pricing {
        amount
        text
        amountInFloat
        dollar
        cents
      }
      name
      ancillaries {
        name
        description
        tag
        offerType
        coreAttribute
      }
      price {
        type
        amount
        dollar
        cents
        strikeThroughInfo {
          strikeThroughPerPerson
          savings {
            amount
            inPercent
            inDollars
            inCents
          }
        }
        packagesPriceData {
          totalCost
          displayTotalCost
          totalCostWithHotelMandatoryFees
          totalPayNow
          totalPayLater
          totalSavings
          displayTotalSavings
          totalStrikethrough
          displayTotalStrikethrough
          totalCostPerTraveler
          displayPerPersonCost
          originalCostPerTraveler
          totalHotelMandatoryFees
          roomMandatoryFees
          perPersonSavings
          totalCostPerTravelerWithFees
        }
      }
      seatsAvailable
      seatsAvailableText
      fareType
      legroom
    }
    price {
      type
      currencyCode
      currencySymbol
      amount
      dollar
      cents
      creditSummary {
        creditAvailable
        creditApplied
        forfeitAmount
        changeFee
      }
      packagesPriceData {
        totalCost
        totalCostWithHotelMandatoryFees
        totalPayNow
        totalPayLater
        totalSavings
        displayTotalSavings
        totalStrikethrough
        totalCostPerTraveler
        originalCostPerTraveler
        totalHotelMandatoryFees
        roomMandatoryFees
        perPersonSavings
        totalCostPerTravelerWithFees
      }
    }
    allFareBrandNames
    marketingAirlines {
      code
      name
      image
    }
    airlines {
      marketingAirline
      name
      code
      image
    }
    slices {
      id
      merchandisingBadges {
        title
        colorScheme
      }
      sliceKey
      duration
      durationInMinutes
      stops
      isOvernight
      overnightDays
      displayText {
        operatedByText
        carrierText
      }
      departInfo {
        airport {
          code
          name
          isoCountryCode
          displayLocation
        }
        time {
          dateTime
          displayTime
          displayDate
        }
      }
      arrivalInfo {
        airport {
          code
          name
          isoCountryCode
          displayLocation
        }
        time {
          dateTime
          displayTime
          displayDate
        }
      }
      layoverInfo {
        id
        duration
        airport {
          code
          name
        }
      }
      segments {
        stopQuantity
        isOvernight
        seatsAvailable
        equipment
        id
        marketingAirline
        operatingAirline
        displayText {
          operatedByText
        }
        flightNumber
        formattedDate
        cabinClass
        isBEC
        duration
        isSubjectToGovtApproval
        departInfo {
          airport {
            code
            name
          }
          time {
            dateTime
            displayTime
            displayDate
          }
        }
        arrivalInfo {
          airport {
            code
            name
          }
          time {
            dateTime
            displayTime
            displayDate
          }
        }
      }
    }
    voidWindowInfo {
      timeStamp
      tzDesignator
      cancelTimeZone
      clientUTCDateTime
      hoursLeft
    }
    totalPriceWithDecimal {
      dollar
      cents
      price
    }
    operatedByAirlines {
      flightNumber
      airline
    }
    proposalComponents {
      type
      itemKey
      priceKey
      componentKey
      componentIndex
      hotelId
      hotelStarRating
    }
    pricingMerchandisings {
      value
      colorScheme
      key
    }
  }

  }

  recommendedListings {
    
  ... on AirExpressDealsCandidates {
    isExpressDeal
    isFused
    id: exID
    itemKey
    priceKey
    sameDayDepartHoursBeforeTravel
    sameDayDepartMinsBeforeTravelDial
    tripType
    listingPosition
    exdOpenJaw: openJaw
    budgetSaver {
      tag
      longCopy
      shortCopy
    }
    totalPriceWithDecimal {
      dollar
      cents
      price
    }
    price {
      type
      currencyCode
      currencySymbol
      amount
      dollar
      cents
    }

    fareBrands {
      price {
        type
        amount
      }
    }
    slice {
      id
      sliceKey
      stopsText
      maximumStops
      cabinClass
      mayArriveNextDay
      carryOnBagAllowed
      checkedBagAllowed
      carryOnBagOption
      allowedEquipment
      arrivalText
      partOfDay
      ancillaries {
        name
        inclusion
        description
      }
      arrivalWindow {
        start
        end
        exclusionStart
        exclusionEnd
      }
      departureWindow {
        start
        end
        exclusionStart
        exclusionEnd
        timeRange
      }
      origin {
        code
        openJawCopy
      }
      destination {
        code
        openJawCopy
      }
      alternateOriginAirport
      alternateDestinationAirport
    }
    pricingInfo {
      currencyCode
      totalFare: totalTripCost
      comparativeRetailPrice
      savings {
        inPercent
        inDollars
      }
    }
    pricingMerchandisings {
      value
      colorScheme
    }
  }

    
  ... on AirListingsRtlItinerary {
    isExchangeFlight
    id
    itemKey
    priceKey
    hasRecommendedBundleProposal
    seatsAvailable
    isFused
    isBEC
    listingPosition
    fareBrands {
      priceKey
      isSelected
      ancillaryInclusionInfo
      pricing {
        amount
        text
        amountInFloat
        dollar
        cents
      }
      name
      ancillaries {
        name
        description
        tag
        offerType
        coreAttribute
      }
      price {
        type
        amount
        dollar
        cents
        strikeThroughInfo {
          strikeThroughPerPerson
          savings {
            amount
            inPercent
            inDollars
            inCents
          }
        }
        packagesPriceData {
          totalCost
          displayTotalCost
          totalCostWithHotelMandatoryFees
          totalPayNow
          totalPayLater
          totalSavings
          displayTotalSavings
          totalStrikethrough
          displayTotalStrikethrough
          totalCostPerTraveler
          displayPerPersonCost
          originalCostPerTraveler
          totalHotelMandatoryFees
          roomMandatoryFees
          perPersonSavings
          totalCostPerTravelerWithFees
        }
      }
      seatsAvailable
      seatsAvailableText
      fareType
      legroom
    }
    price {
      type
      currencyCode
      currencySymbol
      amount
      dollar
      cents
      creditSummary {
        creditAvailable
        creditApplied
        forfeitAmount
        changeFee
      }
      packagesPriceData {
        totalCost
        totalCostWithHotelMandatoryFees
        totalPayNow
        totalPayLater
        totalSavings
        displayTotalSavings
        totalStrikethrough
        totalCostPerTraveler
        originalCostPerTraveler
        totalHotelMandatoryFees
        roomMandatoryFees
        perPersonSavings
        totalCostPerTravelerWithFees
      }
    }
    allFareBrandNames
    marketingAirlines {
      code
      name
      image
    }
    airlines {
      marketingAirline
      name
      code
      image
    }
    slices {
      id
      merchandisingBadges {
        title
        colorScheme
      }
      sliceKey
      duration
      durationInMinutes
      stops
      isOvernight
      overnightDays
      displayText {
        operatedByText
        carrierText
      }
      departInfo {
        airport {
          code
          name
          isoCountryCode
          displayLocation
        }
        time {
          dateTime
          displayTime
          displayDate
        }
      }
      arrivalInfo {
        airport {
          code
          name
          isoCountryCode
          displayLocation
        }
        time {
          dateTime
          displayTime
          displayDate
        }
      }
      layoverInfo {
        id
        duration
        airport {
          code
          name
        }
      }
      segments {
        stopQuantity
        isOvernight
        seatsAvailable
        equipment
        id
        marketingAirline
        operatingAirline
        displayText {
          operatedByText
        }
        flightNumber
        formattedDate
        cabinClass
        isBEC
        duration
        isSubjectToGovtApproval
        departInfo {
          airport {
            code
            name
          }
          time {
            dateTime
            displayTime
            displayDate
          }
        }
        arrivalInfo {
          airport {
            code
            name
          }
          time {
            dateTime
            displayTime
            displayDate
          }
        }
      }
    }
    voidWindowInfo {
      timeStamp
      tzDesignator
      cancelTimeZone
      clientUTCDateTime
      hoursLeft
    }
    totalPriceWithDecimal {
      dollar
      cents
      price
    }
    operatedByAirlines {
      flightNumber
      airline
    }
    proposalComponents {
      type
      itemKey
      priceKey
      componentKey
      componentIndex
      hotelId
      hotelStarRating
    }
    pricingMerchandisings {
      value
      colorScheme
      key
    }
  }

  }

  filterDefaults {
    SORT_OPTIONS {
      primaryLabel
      value
      isSelected
    }

    DEFAULT_TAB_ITEMS {
      label
      name
    }
    NUM_OF_STOPS {
      primaryLabel
      value
      checked
      secondaryLabel
      wrapLabel
      disabled
      count
    }
    AIRLINES {
      value
      primaryLabel
      secondaryLabel
      checked
      disabled
      count
    }
    AIRPORTS {
      originAirports {
        value
        primaryLabel
        disabled
        checked
        secondaryLabel
        minPrice
        count
      }

      destinationAirports {
        value
        primaryLabel
        disabled
        checked
        secondaryLabel
        minPrice
        count
      }
    }
    TIME {
      sliceRefId
      destinationCode
      originCode
      categories {
        takeoff {
          timebands {
            icon
            label
            timeRange
            disable
          }
        }
        landing {
          timebands {
            icon
            label
            timeRange
            disable
          }
        }
      }
    }
    DATE {
      value
      primaryLabel
      secondaryLabel
      checked
      disabled
      wrapLabel
      isExact
    }
    SLICE_ARRAY {
      sliceRefId
      minDuration
      maxDuration
      minTakeoffTime
      maxTakeoffTime
      minLandingTime
      maxLandingTime
    }
    ATTRIBUTES {
      value
      checked
      disabled
      primaryLabel
    }
  }
  hasAppInstalled


      displayableExpressDeals {
        
  ... on AirExpressDealsCandidates {
    isExpressDeal
    isFused
    id: exID
    itemKey
    priceKey
    sameDayDepartHoursBeforeTravel
    sameDayDepartMinsBeforeTravelDial
    tripType
    listingPosition
    exdOpenJaw: openJaw
    budgetSaver {
      tag
      longCopy
      shortCopy
    }
    totalPriceWithDecimal {
      dollar
      cents
      price
    }
    price {
      type
      currencyCode
      currencySymbol
      amount
      dollar
      cents
    }

    fareBrands {
      price {
        type
        amount
      }
    }
    slice {
      id
      sliceKey
      stopsText
      maximumStops
      cabinClass
      mayArriveNextDay
      carryOnBagAllowed
      checkedBagAllowed
      carryOnBagOption
      allowedEquipment
      arrivalText
      partOfDay
      ancillaries {
        name
        inclusion
        description
      }
      arrivalWindow {
        start
        end
        exclusionStart
        exclusionEnd
      }
      departureWindow {
        start
        end
        exclusionStart
        exclusionEnd
        timeRange
      }
      origin {
        code
        openJawCopy
      }
      destination {
        code
        openJawCopy
      }
      alternateOriginAirport
      alternateDestinationAirport
    }
    pricingInfo {
      currencyCode
      totalFare: totalTripCost
      comparativeRetailPrice
      savings {
        inPercent
        inDollars
      }
    }
    pricingMerchandisings {
      value
      colorScheme
    }
  }

      }
    }
  }
"""

# airPriceResponse: one fare: baggage, price parts, fare brands.
FLIGHT_DETAILS_OPERATION = "airPriceResponse"
FLIGHT_DETAILS = """
query airPriceResponse($input: AirPriceRequest) {
    airPriceResponse(input: $input) {
      # rawResponse
      isFireFly
      itemKey
      priceKey
      isFused
      isBEC
      isSeatEligible
      isPaidBaggageEligible
      
  baggage {
    disclaimer
    data {
      sliceId
      airlineCode
      airlineName
      airlineLogo
      baggageInfoUrl
      baggageOptions {
        type
        bags {
          id
          name
          availability
          cost
          currencyCode
          weight
          dimensions
        }
      }
    }
  }

      
  error {
    type
    code
    desc
    message
    status
		reason
		reason_code
  }

      
  airline {
    code
    name
    smallImage
  }

      
  airport {
    code
    name
    city
    state
    country
    latitude
    longitude
    isoCountryCode
    gmtTimeZoneOffset
    location
    cityId
  }

      
  equipment {
    code
    name
    type
  }

      
  slices {
    id
    stops
    isOvernight
    overnightDays
    willArriveOnDiffDate
    voidWindowInfo {
      timeStamp
      tzDesignator
      cancelTimeZone
      clientUTCDateTime
      hoursLeft
      minutesLeft
    }
    
  displayAirline {
    name
    code
    smallImage
    shortName
  }

    
  displayText {
    stopsText
    cabinClassDisclosureText
    departureOpenJaw
    arrivalOpenJaw
  }

    duration
    durationInSeconds
    departInfo {
      
  airport {
    code
    name
    city
    state
    isoCountryCode
    displayLocation
  }

      
  time {
    dateTime
    displayTime
    displayDate
  }

    }
    arrivalInfo {
      
  airport {
    code
    name
    city
    state
    isoCountryCode
    displayLocation
  }

      
  time {
    dateTime
    displayTime
    displayDate
  }

    }
    layoverInfo {
      id
      duration
      airport {
        code
        name
      }
    }
    
  segments {
    id
    cabinName
    cabinClass
    flightNumber
    equipment
    stopQuantity
    duration: formattedDuration
    isOvernight
    flightNumber
    marketingAirline
    operatingAirline
    isSubjectToGovtApproval
    seatsAvailable
    
  displayAirline {
    name
    code
    smallImage
    shortName
  }

    departInfo {
      isAltAirport
      
  airport {
    code
    name
    city
    state
    isoCountryCode
    displayLocation
  }

      
  time {
    dateTime
    displayTime
    displayDate
  }

    }
    arrivalInfo {
      isAltAirport
      
  airport {
    code
    name
    city
    state
    isoCountryCode
    displayLocation
  }

      
  time {
    dateTime
    displayTime
    displayDate
  }

    }
    
  displayText {
    flightNumber
    displayCabinName
    equipmentText
    planeChangeText
    differentAirportText
    operatedByText
    layoverText
  }

  }

  }

      
  price {
    type
    currencyCode
    currencySymbol
    amount
    dollar
    cents
    baseFare
    taxesAndFees
    creditSummary {
      creditAvailable
      creditApplied
      forfeitAmount
      changeFee
    }
  }

      
  voidWindowInfo {
    timeStamp
    hoursLeft
  }

      
fareBrandsInfo {
  defaultBrandsBySliceId {
    id
    value
  }
  keysBySliceId {
    id
    value
  }
  initialSelections {
    id
    value
  }
  fareBrandsByKey {
    defaultBrand
    bookingClasses
    groupId
    refId
    contentSourceId
    name
    displayName
    description
    key
    brandTier
    airline
    fareDifference
    isFareDifferenceNegative
    isSelected
    itineraryType
    totalFare
    splitTicketFees
    fareInfoList {
      fareBasisCode
    }
    ancillaries {
      description
      name
      offerType
      coreAttribute
      displayOrderingVal
      tag
      setiDisplayOrderingVal
    }
    coreFBAncillaries {
      color
      description
      icon
      name
      modifier
      index
    }
    sliceIds
    totalUpsellDisplayPrice {
      amount
      currency
    }
    fees {
      amount
      currency
    }
    tax {
      amount
      currency
    }
    fare {
      amount
      currency
    }
    pricing {
      amount
      text
      ctaText
      amountInFloat
    }
    pricingMerchandisings {
      key
      value
      colorScheme
    }
    strikeThroughInfo {
      strikeThroughPerPerson
      savings {
        amount
        inPercent
        inDollars
        inCents
      }
    }

  }
  upsellOptions {
    groupId
    refId
    token
    itemDetailsKey
    cartToken
    priceKey
    
  changeFeeInfo {
    fees {
      amount
      currencyCode
      currencySymbol
    }
    feeDescription
    isChangeAllowed
    period {
      period_type
      value
      unit
    }
      description
  }

    fareFamilyReference
    isPaidBaggageEligible
    isSeatEligible
    seatsAvailable
    
  baggage {
    disclaimer
    data {
      sliceId
      airlineCode
      airlineName
      airlineLogo
      baggageInfoUrl
      baggageOptions {
        type
        bags {
          id
          name
          availability
          cost
          currencyCode
          weight
          dimensions
        }
      }
    }
  }

    cabinClassBySegment {
      segmentId
      cabinName
      destAirport
      origAirport
      marketingAirline
    }
    slices {
      id
      
  displayText {
    stopsText
    cabinClassDisclosureText
    departureOpenJaw
    arrivalOpenJaw
  }

      segments {
        id
        cabinName
        cabinClass
        displayText {
          displayCabinName
        }
      }
    }
    
  price {
    type
    currencyCode
    currencySymbol
    amount
    dollar
    cents
    baseFare
    taxesAndFees
    creditSummary {
      creditAvailable
      creditApplied
      forfeitAmount
      changeFee
    }
  }

    savings {
      totalStrikeThroughPrice
      totalSavings
      perPersonSavings
      perPersonStrikeThroughPrice
      savingsPercentage
    }
    totalPackagePrice {
      currency
      amount
    }
    totalUpsellDisplayPrice {
      currency
      amount
    }
    totalCostWithHotelMandatoryFees {
      currency
      amount
    }
    fees {
      amount
      currency
    }
    tax {
      amount
      currency
    }
    fare {
      amount
      currency
    }
    totalPayLater {
      currency
      amount
    }
    totalHotelMandatoryFees {
      currency
      amount
    }
    roomMandatoryFees {
      currency
      amount
    }
  }
  hasOneSliceOnly
  firstSliceIdWithContent
  
  slices {
  segment {
    arrivalDateTime
    bkgClass
    cabinClass
    cabinName
    departDateTime
    destAirport
    duration
    equipmentCode
    flightNumber
    genericSeatAssgnFlag
    id
    segmentId
    marketingAirline
    origAirport
    overnightFlight
    premiumSeatingFlag
    seatmapAvailable
    seatSelectionAllowed
    allowStandby
    allowCabinUpgrades
    allowPreferredSeating
    allowPriorityBoarding
    stopQuantity
    distance
  }
  brandAttributeMatrix
  fareBrands {
    defaultBrand
    bookingClasses
    groupId
    refId
    contentSourceId
    name
    displayName
    fareInfoList {
      fareBasisCode
    }
    legroom
    ancillaries {
      tag
      description
      name
      offerType
      coreAttribute
      displayOrderingVal
      setiDisplayOrderingVal
    }
    coreFBAncillaries {
      color
      description
      icon
      name
      modifier
      index
    }
    description
    key
    brandTier
    airline
    fareDifference
    isFareDifferenceNegative
    isSelected
    itineraryType
    totalFare
    splitTicketFees
    sliceIds
    totalUpsellDisplayPrice {
      amount
      currency
    }
    totalFare
    fees {
      amount
      currency
    }
    tax {
      amount
      currency
    }
    fare {
      amount
      currency
    }
    pricing {
      amount
      ctaText
      text
      amountInFloat
    }
    enrichedContent {
      image
      content {
          title
          description
      }
    }
    pricingMerchandisings {
      key
      value
      colorScheme
    }
    strikeThroughInfo {
      strikeThroughPerPerson
      savings {
        amount
        inPercent
        inDollars
        inCents
      }
    }
    
  }
  duration
  id
  airlineName
  airlineLogo
  origAirportCode
  destAirportCode
  sliceId
  willRenderContent
  selectedBrandIndex
}

}

      
  passengers {
    ADULT
    CHILD
    INFANT
    LAP_INFANT
    MILITARY
    SEAT_INFANT
    SENIOR_CITIZEN
  }

    }
  }
"""

# airPriceGuideRetailOW: the cheapest fare per departure date.
FLIGHT_PRICE_GUIDE_OPERATION = "airPriceGuideRetailOW"
FLIGHT_PRICE_GUIDE = """
query airPriceGuideRetailOW($input:AirPriceGuideRequest) {
    
airPriceGuide(input: $input) {
  error {
    type
    code
    message
  }
  total
  viewers
  records {
    viewers
    destinations {
      airportCode
      cityCode
      stateCode
      countryCode
    }
    origins {
      airportCode
      cityCode
      stateCode
      countryCode
    }
    displayContent {
      displayPrice
      displayDate
    }
    dates
    cabinClass
    paxChild
    paxInfant
    paxAdult
    isSuperSearchItin
    isSuperSearchBotItin
    isFirefly
    currencyCode
    minimumFare {
      isPrivateFare
      currency
      validatingCarrier
      amtPerPax
      currencySymbol
      commonAttributes {
        takeOffTimes
        landingTimes
      }
      listOfStops {
        sliceId
        stops
      }
    }
  }
}

  }
"""

# rcSearch: every rental car of a search, with the page's filter lists.
CAR_SEARCH_OPERATION = "rcSearch"
CAR_SEARCH = """
fragment vehicleHighlights on VehicleHighlight {
  label
  displayStyle {
    emphasis
    palette
  }
}

fragment cancellationDetails on CancellationDetails {
  type
  heading
  description
}

fragment vehicleFieldsCore on Vehicle {
  score
  dealType
  groupId
  id
  itemKey
  categoryIds
  code
  nameDisplay
  expressTier
  expressLogos {
    name
    image88X44
  }
  exampleDisplay
  ratings {
    rating
    maxRating
    numberOfReviews
    partnerName
    heading
    paragraph
  }
  imageUrl
  isDriverAgeRequired
  isExactMakeAndModel
  isRequestedRate
  partner {
    name
    nameShort
    code
    url
  }
  isPartnerRevealParticipant
  isFeaturedPartner
  priceFilterCategory
  preCheckInDisplay
  vehicleHighlights {
    ...vehicleHighlights
  }
  preCheckInDescriptionDisplay
  vehicleFeatures {
    bagCapacity
    peopleCapacity
    partnerChoiceVehicle
    mileage
    mileageUnit
    isAC
    isHybrid
    isLimitedForLocalRenter
    isPayAtBooking
    isUnlimitedMileage
    transmission
    fuelType
    numberOfDoors
    inclusions
    promotionInclusions {
      text
    }
  }
  pickupLocation {
    locationId
    displayName
    airportCode
    counterType
    counterDisplayName
    counterRating
    lat
    lng
    distanceFromSearchLocation
    cityName
    associatedCityName
    city
    countryCode
    countryName
    line1
    postalCode
    provinceCode
    isExactAddress
    isExactAddressDisplay
  }
  returnLocation {
    locationId
    displayName
    airportCode
    cityName
    counterType
    counterDisplayName
    lat
    lng
    provinceCode
    isExactAddress
    isExactAddressDisplay
  }
  numRentalDays
  isPeerToPeer
  isPeerToPeerParticipant
  peerToPeerHostAttributes {
    numberOfReviews
    vehicleRating
    allStarHost
  }
  peerToPeerBookingGuidelines {
    badgeCopy
    heading
    subHeading
    points {
      heading
      items
    }
  }
  cancellationSummary {
    ...cancellationDetails
  }
  rate {
    cancellationDetails {
      ...cancellationDetails
    }
    isPrepay
    currencyCode
    currencySymbol
    totalPrice
    dailyPrice
    dailyPricePrefix
    rateHugTop {
      type
      heading
      helperText
      icon
    }
    ratePlan
    rateDistance {
      extraChargePerUnit
    }
    strikeDailyPrice
    strikeTotalPrice
    strikethroughPriceEndDisplay
    savingsPercent
    savingsPriceDaily
    savingsPriceTotal
    showAllInclusivePricing
    isCreditCardRequired
    isCancellationAllowed
    isEmployee
    isVip
    qualifiesForDealsFilter
    isFreeCancellation
    isRecommended
    itemKey
    checkoutUrl
    couponSavingsDaily
    couponSavingsPercent
    couponSavingsTotal
    detailsKey
    tags
    promoMerchandising {
      message
      displayStyle {
        backgroundColor
        textColor
        emphasis
        palette
      }
    }
  }
}

fragment vehicleFields on Vehicle {
  ...vehicleFieldsCore
  vehicleCollection {
    label
    description
    iconName
    type
    items {
      ...vehicleFieldsCore
    }
  }
}

query rcSearch($pickupDateTime: String!, $returnDateTime: String!, $pickupLocation: String!, $returnLocation: String!, $apc: String, $clientCountryCode: String, $clientDate: String, $combineRates: Boolean, $couponCode: String, $currencyCode: String, $dct: String, $dealCampaigns: String, $detailsKey: String, $discountPartnerCode: String, $driverAge: String, $hideExpressDeals: Boolean, $includePeerToPeer: Boolean, $isAirportSearch: Boolean, $isPosIntl: Boolean, $isSignedIn: Boolean, $isUsOrCa: Boolean, $lang: String, $limitPeerToPeer: Boolean, $offerToken: String, $paidSearchCode: String, $partnerCodes: String, $partnerCollections: String, $partnerCorpDiscountCode: String, $partnerCorpDiscountNumbers: String, $partnerLoyaltyCodes: String, $partnerPromotionCode: String, $partnerPromotionCodes: String, $partnerRateCode: String, $partnerRateCodes: String, $plfCode: String, $preferredPartner: String, $preferredPartnerCode: String, $removePartner: String, $removeVehicleId: String, $rguid: String, $securityDeposit: String, $seti: [SetiValues], $sort: String, $sourceId: String, $useDailyPrice: Boolean, $includePartnerReveal: Boolean) {
  rcSearch(
    pickupDateTime: $pickupDateTime
    returnDateTime: $returnDateTime
    pickupLocation: $pickupLocation
    returnLocation: $returnLocation
    apc: $apc
    clientCountryCode: $clientCountryCode
    clientDate: $clientDate
    combineRates: $combineRates
    couponCode: $couponCode
    currencyCode: $currencyCode
    dct: $dct
    dealCampaigns: $dealCampaigns
    detailsKey: $detailsKey
    discountPartnerCode: $discountPartnerCode
    driverAge: $driverAge
    hideExpressDeals: $hideExpressDeals
    includePeerToPeer: $includePeerToPeer
    isAirportSearch: $isAirportSearch
    isPosIntl: $isPosIntl
    isSignedIn: $isSignedIn
    isUsOrCa: $isUsOrCa
    lang: $lang
    limitPeerToPeer: $limitPeerToPeer
    offerToken: $offerToken
    paidSearchCode: $paidSearchCode
    partnerCodes: $partnerCodes
    partnerCollections: $partnerCollections
    partnerCorpDiscountCode: $partnerCorpDiscountCode
    partnerCorpDiscountNumbers: $partnerCorpDiscountNumbers
    partnerLoyaltyCodes: $partnerLoyaltyCodes
    partnerPromotionCode: $partnerPromotionCode
    partnerPromotionCodes: $partnerPromotionCodes
    partnerRateCode: $partnerRateCode
    partnerRateCodes: $partnerRateCodes
    plfCode: $plfCode
    preferredPartnerCode: $preferredPartnerCode
    removePartner: $removePartner
    removeVehicleId: $removeVehicleId
    rguid: $rguid
    securityDeposit: $securityDeposit
    seti: $seti
    sourceId: $sourceId
    useDailyPrice: $useDailyPrice
    includePartnerReveal: $includePartnerReveal
  ) {
    content {
      listings {
        modals {
          express {
            whatAre
            description
            willISave {
              question
              answer
              icon
            }
            howDoesItWork {
              question
              answer
              icon
            }
            whatElse {
              question
              answer
              icon
            }
          }
        }
      }
    }
    categoriesBySize
    counterRatings {
      partnerLocations {
        id
        averageRating
        numberOfReviews
        ratings {
          ratingCategoryType
          numberOfReviews
          rating
          text
        }
      }
      categories {
        ratingCategoryType
        ratingLabel
      }
    }
    couponValid
    couponCode
    pickupDateTime
    returnDateTime
    pickupDate
    returnDate
    pickupTime
    returnTime
    offerToken
    isDiscountCodesFailed
    isOneWay
    promotions {
      code
      name
      banner {
        message
        heading
        includeTermsAndConditions
        rank
        displayStyle {
          backgroundColor
          textColor
        }
      }
      termsAndConditions
    }
    vehicles(orderBy: $sort, preferredPartner: $preferredPartner) {
      ...vehicleFields
    }
    filters {
      id
      analyticsAction
      heading
      filterItems {
        id
        analyticsAction
        analyticsEvent
        analyticsLabel
        count
        currency
        currencyCode
        filterGroupDisplayOrder
        filterGroupId
        filterGroupLabel
        filterGroupLabelDescription
        filterId
        imageUrl
        key
        label
        labelDescription
        maxBagCapacity
        maxPeopleCapacity
        minPrice
        minTotalPrice
        priceEnd
        priceRange
        priceStart
        vehicleCodes
      }
    }
    gaData {
      advancedPurchase
      apAndLos
      lengthOfStay
    }
  }
}
"""
